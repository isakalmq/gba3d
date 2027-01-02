#!/usr/bin/env python3
"""Writes the model viewer, a static site (docs/model-viewer.md).

    python3 tools/modelviewer/build.py --rom build/emerald.gba [--out build/viewer] [--serve [PORT]]

Every model with what the game draws in its place beside it, most used first, with comments to hand
to an agent. Needs Node (npm gets three.js and gltfpack, package-lock.json) and `make data-tool`.

The site holds no graphics of the game: the page draws them from the visitor's own ROM. --serve
opens the site on this computer, and there the page finds the ROM by itself."""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from catalogue import ASSETS, ROOT, Catalogue  # noqa: E402

HERE = Path(__file__).resolve().parent
NODE = HERE / "node_modules"
THREE = NODE / "three"
LIBRARY = {  # where the page's import map (index.html) finds three.js
    "three.module.js": "build/three.module.js",
    "three.core.js": "build/three.core.js",
    "LICENSE": "LICENSE",
    "addons/loaders/GLTFLoader.js": "examples/jsm/loaders/GLTFLoader.js",
    "addons/utils/BufferGeometryUtils.js": "examples/jsm/utils/BufferGeometryUtils.js",
    "addons/utils/SkeletonUtils.js": "examples/jsm/utils/SkeletonUtils.js",
    "addons/libs/meshopt_decoder.module.js": "examples/jsm/libs/meshopt_decoder.module.js",
}
# Compressed, but with the names and the units the shaders and the page go by: named nodes (-kn) and
# materials (-km), attributes no texture needs (-kv), positions and UVs as floats (-vpf, -vtf).
PACK = ["-cc", "-kn", "-km", "-kv", "-vpf", "-vtf"]


def install() -> None:
    lock = HERE / "package-lock.json"
    installed = NODE / ".package-lock.json"
    if installed.exists() and installed.stat().st_mtime >= lock.stat().st_mtime:
        return
    subprocess.run(["npm", "ci", "--no-audit", "--no-fund", "--silent"], cwd=HERE, check=True)
    installed.touch()


def pack(models: list[str], out: Path) -> None:
    """Compress the models into `out`, those that changed since the last time."""

    def one(model: str) -> str:
        source, target = ASSETS / f"{model}.glb", out / f"{model}.glb"
        if target.exists() and target.stat().st_mtime > max(source.stat().st_mtime, Path(__file__).stat().st_mtime):
            return ""
        target.parent.mkdir(parents=True, exist_ok=True)
        command = ["node", str(NODE / "gltfpack/cli.js"), "-i", str(source), "-o", str(target), *PACK]
        done = subprocess.run(command, capture_output=True, text=True, check=False)
        if "invalid GLTF" in done.stderr + done.stdout:  # Kenney's, which bend the format's rules: as they are
            shutil.copyfile(source, target)
            return ""
        return f"{model}: {done.stderr or done.stdout}" if done.returncode else ""

    with ThreadPoolExecutor(os.cpu_count() or 1) as pool:
        if failed := [f for f in pool.map(one, models) if f]:
            sys.exit("gltfpack failed:\n" + "\n".join(failed))
    for old in [p for p in out.rglob("*.glb") if p.relative_to(out).with_suffix("").as_posix() not in models]:
        old.unlink()


def revision() -> str:
    """The commit the site shows. In CI a PR's checkout is its merge with main: GBA3D_REVISION names its own."""
    if given := os.environ.get("GBA3D_REVISION"):
        return given[:10]
    done = subprocess.run(["git", "rev-parse", "--short=10", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return done.stdout.strip() or "unknown"


def build(rom: Path, out: Path) -> None:
    install()
    catalogue = Catalogue(rom)
    site = {"revision": revision(), **catalogue.json()}
    out.mkdir(parents=True, exist_ok=True)
    pack(sorted(catalogue.models.docs), out / "models")
    shutil.copytree(HERE / "web", out, dirs_exist_ok=True)
    for name, source in LIBRARY.items():
        (out / "lib" / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(THREE / source, out / "lib" / name)
    # the game's own shaders, which the page runs (web/godot_shader.js)
    shaders = {
        "res://assets/" + p.relative_to(ASSETS).as_posix(): p.read_text(encoding="utf-8")
        for folder in ("lighting", "terrain")
        for p in sorted((ASSETS / folder).glob("*.gdshader*"))
        if p.suffix != ".uid"
    }
    shutil.copyfile(ASSETS / "terrain/meadow.png", out / "meadow.png")  # the picture of a berry bed's soil
    (out / "shaders.json").write_text(json.dumps(shaders), encoding="utf-8")
    (out / "catalogue.json").write_text(json.dumps(site, separators=(",", ":")), encoding="utf-8")
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"{out}: {len(site['items'])} things, {size / 1e6:.0f} MB")


class Handler(http.server.SimpleHTTPRequestHandler):
    """The site, and the ROM from where it lies (it is never copied into the site)."""

    def __init__(self, *args, rom: Path, **kwargs):
        self.rom = rom
        super().__init__(*args, **kwargs)

    def translate_path(self, path: str) -> str:
        return str(self.rom) if path.split("?")[0] == "/rom.gba" else super().translate_path(path)

    def log_message(self, *args) -> None:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "build/viewer")
    parser.add_argument("--serve", type=int, nargs="?", const=8100, metavar="PORT")
    args = parser.parse_args()
    build(args.rom, args.out)
    if args.serve:
        handler = functools.partial(Handler, directory=str(args.out), rom=args.rom.resolve())
        print(f"http://localhost:{args.serve}/ (Ctrl+C stops it)")
        http.server.ThreadingHTTPServer(("127.0.0.1", args.serve), handler).serve_forever()


if __name__ == "__main__":
    main()
