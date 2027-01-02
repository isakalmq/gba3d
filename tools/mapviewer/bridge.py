"""The bridge's own readings of a game, for the Python tools: runs gba3d-data
(native/tools/gba3d_data.cpp), so ROM map loading and the ground fill exist once, in C++.

The tool is built with the bridge (`make data-tool`, or any `make test`); GBA3D_DATA_TOOL
names another binary."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOL = Path(os.environ.get("GBA3D_DATA_TOOL", ROOT / "build/native/tools/gba3d-data"))


def run(*args: str, stdin: str | None = None) -> dict:
    if not TOOL.exists():
        raise RuntimeError(f"{TOOL} is missing: build it with `make data-tool`")
    r = subprocess.run([str(TOOL), *args], input=stdin, capture_output=True, text=True, check=False)
    if r.returncode != 0:  # the input was wrong: not a ROM of a game it knows, bad cells
        raise ValueError(r.stderr.strip() or f"gba3d-data {args[0]} failed")
    return json.loads(r.stdout)


def maps(rom: bytes | str | Path) -> dict:
    """Every map in a ROM (a path, or the image itself) as GridReader::load reads it:
    {"game_code", "maps": [{group, num, name, section, map_type, layout_id, width, height,
    blocks, behaviors, border, primary, secondary}], "attributes": {"0xPRI,0xSEC": [...]}}."""
    if isinstance(rom, (str, Path)):
        return run("maps", str(rom))
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".gba") as f:
        f.write(rom)
        f.flush()
        return run("maps", f.name)


def objects(rom: str | Path) -> dict:
    """What stands on every map of a ROM, as ObjectMap::find reads it: {"game_code", "maps": [{group,
    num, name, section, map_type, layout, width, height, "objects": [{type, x, y, width, height, mirrored, piece}]}]}."""
    return run("objects", str(rom))


def fill_ground(cells: list[int], w: int, h: int, classes: list[tuple[str, bool]], levels=None) -> list[int]:
    """emerald::fill_ground: unknown cells (-1) of a w x h grid take the commonest class around
    them, ring by ring; `classes` are (name, fill_last). Cells nothing reaches stay -1."""
    payload = {
        "width": w,
        "height": h,
        "classes": [{"name": n, "fill_last": last} for n, last in classes],
        "cells": cells,
    }
    if levels is not None:
        payload["levels"] = levels
    return run("fill-ground", stdin=json.dumps(payload))["cells"]
