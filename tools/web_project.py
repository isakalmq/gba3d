#!/usr/bin/env python3
"""Make the copy of the Godot project that `make web` exports, with lighter characters in it.

  python3 tools/web_project.py [OUT]      # default: build/web-project; run `make godot` first

The generated characters are most of what a browser would download, and have several times the
triangles the game's camera shows. This makes light copies of them with headless Blender
(tools/blender/characters/lighten.py) and puts those in the copy. godot/ itself, and so the
desktop build, keeps the full models. The copy takes godot/'s import along, so Godot imports
only the light models again.

The light models stay in build/web-characters, where the next run reuses the ones whose full
model hasn't changed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_blender_exports import read_glb  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CHARACTERS = Path("assets/characters/generated")
SCRIPT = ROOT / "tools/blender/characters/lighten.py"
LIGHT = ROOT / "build/web-characters"


def triangles(doc: dict) -> int:
    return sum(doc["accessors"][p["indices"]]["count"] // 3 for m in doc["meshes"] for p in m["primitives"])


def parts(doc: dict) -> dict:
    """What the client looks up in a character by name, or needs to draw it."""
    primitives = [p for m in doc["meshes"] for p in m["primitives"]]
    return {
        "nodes": sorted((n.get("name", ""), json.dumps(n.get("extras"), sort_keys=True)) for n in doc["nodes"]),
        "materials": sorted(m["name"] for m in doc["materials"]),
        "animations": sorted(a["name"] for a in doc["animations"]),
        "bones": sorted(doc["nodes"][j]["name"] for s in doc["skins"] for j in s["joints"]),
        "images": sorted(i.get("name", "") for i in doc.get("images", [])),
        "attributes": sorted({a for p in primitives for a in p["attributes"]}),
    }


def problems(full: dict, light: dict) -> list[str]:
    """What a light copy lost besides triangles, given both models' glTF documents."""
    found = [f"its {name} differ" for name, value in parts(full).items() if parts(light)[name] != value]
    if triangles(light) >= 0.7 * triangles(full):
        found.append(f"it has {triangles(light)} of {triangles(full)} triangles")
    return found


def lighten(models: list[Path]) -> None:
    """Bring LIGHT up to date with the full models."""
    LIGHT.mkdir(parents=True, exist_ok=True)
    script = SCRIPT.read_bytes()
    made_from = {m: hashlib.sha256(script + m.read_bytes()).hexdigest() for m in models}

    def stamp(model: Path) -> Path:
        return LIGHT / f"{model.stem}.sha256"

    stale = [m for m in models if not stamp(m).exists() or stamp(m).read_text() != made_from[m]]
    if not stale:
        return
    blender = shutil.which("blender")
    if not blender:
        sys.exit(
            "The web build's lighter characters need Blender on PATH (tools/setup_cloud.sh installs it).\n"
            "`make web WEB_CHARACTERS=full` builds without it, with a download about 45 MB larger."
        )
    jobs = min(os.cpu_count() or 1, len(stale))

    def run(batch: list[Path]) -> str:
        command = [blender, "-b", "--factory-startup", "--python-exit-code", "1", "-P", str(SCRIPT), "--", str(LIGHT)]
        done = subprocess.run(command + [str(m) for m in batch], capture_output=True, text=True)
        return "" if done.returncode == 0 else (done.stdout + done.stderr)[-3000:]

    print(f"Making {len(stale)} lighter characters")
    with ThreadPoolExecutor(jobs) as pool:
        failed = [log for log in pool.map(run, [stale[i::jobs] for i in range(jobs)]) if log]
    if failed:
        sys.exit("Blender failed:\n" + "\n".join(failed))
    wrong = {m.name: problems(read_glb(m)[0], read_glb(LIGHT / m.name)[0]) for m in stale}
    wrong = {name: found for name, found in wrong.items() if found}
    if wrong:
        sys.exit("\n".join(f"{name}'s light copy is wrong: {', '.join(found)}" for name, found in wrong.items()))
    for model in stale:
        stamp(model).write_text(made_from[model])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", nargs="?", type=Path, default=ROOT / "build/web-project")
    out = parser.parse_args().out
    project = ROOT / "godot"
    if not (project / ".godot").is_dir():
        sys.exit("godot/ has no imported assets yet: run `make godot` first")
    models = sorted((project / CHARACTERS).glob("*.glb"))
    lighten(models)
    if out.exists():
        if not (out / "project.godot").exists():
            sys.exit(f"{out} exists and isn't a copy of the project")
        shutil.rmtree(out)
    shutil.copytree(project, out)
    for model in models:
        shutil.copyfile(LIGHT / model.name, out / CHARACTERS / model.name)
    before, after = (
        sum(triangles(read_glb(d / m.name)[0]) for m in models) for d in (project / CHARACTERS, out / CHARACTERS)
    )
    print(f"{out}: {len(models)} characters with {after:,} triangles instead of {before:,}")


if __name__ == "__main__":
    main()
