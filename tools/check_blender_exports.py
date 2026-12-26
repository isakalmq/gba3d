#!/usr/bin/env python3
"""Check that the committed models in godot/assets are what their Blender scripts make now.

A script edited without re-exporting its model (or a model edited by hand) leaves the game
drawing something the script no longer describes. This re-exports models with headless
Blender into a temporary folder and compares each with the committed file of the same name.

  python3 tools/check_blender_exports.py [SCRIPT ...]      # default: the scripts below

Blender versions differ in the bytes they write (the exporter's version string, the order of
vertices), so a model is compared as what it draws: per mesh and material, its triangles
(positions to a millimetre); its materials' colours and factors; its nodes and their
transforms; how many images it carries.
"""

from __future__ import annotations

import argparse
import json
import os
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "godot" / "assets"
DEFAULT = sorted(
    [p for p in (ROOT / "tools/blender/overworld").glob("*.py") if "preview" not in p.name]
    + [ROOT / "tools/blender/littleroot_house.py"]
    + sorted((ROOT / "tools/blender/interior/pieces").glob("*.py"))
)
COMPONENT = {5126: "f", 5123: "H", 5125: "I", 5121: "B"}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def read_glb(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    length = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + length])
    rest = 20 + length
    binary = b""
    if rest + 8 <= len(data):
        size = struct.unpack_from("<I", data, rest)[0]
        binary = data[rest + 8 : rest + 8 + size]
    return doc, binary


def accessor(doc: dict, binary: bytes, index: int) -> list[tuple]:
    a = doc["accessors"][index]
    view = doc["bufferViews"][a["bufferView"]]
    n = WIDTH[a["type"]]
    values = struct.unpack_from(
        f"<{a['count'] * n}{COMPONENT[a['componentType']]}", binary, view.get("byteOffset", 0) + a.get("byteOffset", 0)
    )
    return [values[i * n : (i + 1) * n] for i in range(a["count"])]


def rounded(v, places: int = 3):
    if isinstance(v, (list, tuple)):
        return tuple(rounded(x, places) for x in v)
    return round(v, places) if isinstance(v, float) else v


def summary(path: Path) -> dict:
    """What a model draws, independent of the exporter's byte order."""
    doc, binary = read_glb(path)
    triangles: dict[str, list] = {}
    for mesh in doc.get("meshes", []):
        for prim in mesh["primitives"]:
            material = doc["materials"][prim["material"]]["name"] if "material" in prim else None
            pos = accessor(doc, binary, prim["attributes"]["POSITION"])
            idx = [i[0] for i in accessor(doc, binary, prim["indices"])] if "indices" in prim else range(len(pos))
            idx = list(idx)
            tris = triangles.setdefault(f"{mesh.get('name')}/{material}", [])
            for t in range(0, len(idx) - 2, 3):
                tris.append(tuple(sorted(rounded(pos[idx[t + k]]) for k in range(3))))
    materials = {}
    for m in doc.get("materials", []):
        pbr = m.get("pbrMetallicRoughness", {})
        materials[m["name"]] = rounded(
            (
                pbr.get("baseColorFactor", [1, 1, 1, 1]),
                pbr.get("metallicFactor", 1.0),
                pbr.get("roughnessFactor", 1.0),
                m.get("emissiveFactor", [0, 0, 0]),
                "baseColorTexture" in pbr,
            )
        )
    nodes = sorted(
        (
            n.get("name", ""),
            rounded(n.get("translation", [])),
            rounded(n.get("rotation", [])),
            rounded(n.get("scale", [])),
        )
        for n in doc.get("nodes", [])
    )
    return {
        "triangles": {k: sorted(v) for k, v in triangles.items()},
        "materials": materials,
        "nodes": nodes,
        "images": len(doc.get("images", [])),
    }


def differences(made: Path, committed: Path) -> list[str]:
    a, b = summary(made), summary(committed)
    out = []
    for key in ("materials", "nodes", "images"):
        if a[key] != b[key]:
            out.append(f"{key} differ")
    if set(a["triangles"]) != set(b["triangles"]):
        out.append(f"meshes/materials differ: {sorted(set(a['triangles']) ^ set(b['triangles']))[:4]}")
    for k in sorted(set(a["triangles"]) & set(b["triangles"])):
        if a["triangles"][k] != b["triangles"][k]:
            out.append(
                f"{k}: geometry differs ({len(a['triangles'][k])} triangles made, {len(b['triangles'][k])} committed)"
            )
    return out


def committed_models(name: str) -> list[Path]:
    """The committed files of that name (sign.glb is both the overworld's and a room's)."""
    return sorted(ASSETS.rglob(name))


def check(script: Path, blender: str) -> tuple[bool, str]:
    """Re-exports one script's models: whether they all match, and what to print."""
    lines = []
    ok = True
    with tempfile.TemporaryDirectory() as tmp:
        run = subprocess.run(
            [blender, "-b", "--factory-startup", "-P", str(script), "--", tmp],
            capture_output=True,
            text=True,
            check=False,
        )
        made = sorted(Path(tmp).glob("*.glb"))
        name = Path(script).relative_to(ROOT) if Path(script).is_absolute() else script
        if run.returncode != 0 or not made:
            return False, f"{name}: Blender failed\n{run.stdout[-1500:]}{run.stderr[-1500:]}"
        for glb in made:
            candidates = committed_models(glb.name)
            if not candidates:
                lines.append(f"{name}: {glb.name} isn't committed under godot/assets")
                ok = False
                continue
            # where a name is used twice, the script's model is the one that matches
            found = [(c, differences(glb, c)) for c in candidates]
            match = next((c for c, problems in found if not problems), None)
            if match:
                lines.append(f"ok  {match.relative_to(ROOT)}")
                continue
            ok = False
            for c, problems in found:
                lines.append(f"{c.relative_to(ROOT)} is not what {name} makes now:")
                lines += [f"  {p}" for p in problems]
            lines.append(f"  re-export: blender -b --factory-startup -P {name}")
    return ok, "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scripts", nargs="*", type=Path)
    ap.add_argument("--blender", default="blender")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1, help="Blenders to run at once")
    args = ap.parse_args()
    failed = 0
    # each script gets a Blender of its own, one per core; printed in the scripts' order
    with ThreadPoolExecutor(args.jobs) as pool:
        for ok, report in pool.map(lambda script: check(script, args.blender), args.scripts or DEFAULT):
            print(report, flush=True)
            failed += not ok
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
