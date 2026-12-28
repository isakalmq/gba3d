#!/usr/bin/env python3
"""Draws a turnaround (front, side, from above, top) of a building from its drawing in the game, as a
reference for modelling it. The images are made by a model on OpenRouter, about $0.01 each.

    # 1. cut the building out of its map, enlarged, and read it (X0,Y0,X1,Y1 in tiles)
    python3 tools/blender/building_reference.py VERDANTURF_TOWN 7.75,10.75,13.25,15.25 $SCRATCH/verdanturf_house.png

    # 2. say in a sentence or two what it is, and get the turnaround in $SCRATCH/verdanturf_house_reference.png
    python3 tools/blender/building_reference.py VERDANTURF_TOWN 7.75,10.75,13.25,15.25 $SCRATCH/verdanturf_house.png \\
        --about "It is a small log house with a green tiled gabled roof, pale log walls, one door and two windows."

Keep --about short. A long list of parts takes over from the drawing, and the result gets plainer and less like
it. Only spell out what the model gets wrong by itself: a flat roof with things lying on it, or what rocks hide.

    --model ID    another image model on OpenRouter, such as google/gemini-nano-banana-3 (about $0.06)
    --resolution  768 by default, which other models may not have (1K)
    --rom PATH    default build/emerald.gba (`make rom`); reading maps needs `make data-tool`

The drawing stays the authority: the model guesses what it can't see and may add a door. Keep the images
in the scratchpad, not in the repository. The key comes from OPENROUTER_API_KEY; in a Claude Code cloud
session the network proxy can add it, so no key is needed there. Needs Pillow.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
API = "https://openrouter.ai/api/v1/images"
TILE = 16

# building_reference_style.jpg is our own 3D view, Route 121 with the Safari Zone's entrance.
STYLE = Path(__file__).with_name("building_reference_style.jpg")

# The wording is tried out on several buildings, and the look depends on it: compare the pictures before and
# after a change. Without the lines on the roof, a house gets a roof with one slope.
DESIGN = (
    "Image 1 is the original pixel drawing of a building in a Game Boy Advance game, enlarged. "
    "Image 2 only shows the 3D style of the remake it belongs in: clean, matte solid colours, soft light. "
    "Design a 3D model of the building in image 1 for that world. "
    "Do not copy the pixels literally: square steps, jagged edges, outlines and patches of light or shadow come from "
    "the low resolution, they are not shapes. Work out the real form they stand for and model that. "
    "The drawing looks down from the front, so the roof or top is drawn above the front wall. "
    "Keep the building's proportions, colours, and the number and place of its doors, windows and ornaments. "
    "Do not add anything that is not in the drawing. "
    "Roofs are generally symmetric, and either flat or gabled: the back half of a gabled roof mirrors the front half, "
    "with the ridge in the middle. "
)
SHEET = (
    " Make a model sheet with four views of the same building at the same scale, in a 2x2 grid: front, side, "
    "three-quarter from above, and straight from the top. Every view shows the same building with matching details. "
    "Only the building, without ground, plants or rocks. "
    "Plain light grey background, no text, no labels, no pixel art."
)


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("map", help="the map's name, as in bpee.json (ROUTE111)")
    ap.add_argument("tiles", help="X0,Y0,X1,Y1 in map tiles; fractions are allowed")
    ap.add_argument("out", type=Path, help="where the enlarged drawing goes (.png)")
    ap.add_argument("--about", help="what the building is, in a sentence or two")
    ap.add_argument("--model", default="meta/muse-image-2")
    ap.add_argument("--resolution", default="768")
    ap.add_argument("--rom", type=Path, default=ROOT / "build/emerald.gba")
    return ap.parse_args()


def cut_out(rom: Path, name: str, tiles: str) -> Image.Image:
    """The map's own drawing of those tiles, enlarged to about 1000 pixels without smoothing."""
    sys.path.insert(0, str(ROOT / "tools/mapviewer"))
    from rom import RomMaps

    maps = RomMaps(rom.read_bytes())
    ids = [(g, n) for g, n, m in maps.list() if m == name]
    if not ids:
        sys.exit(f"no map is called {name}")
    width, height, rgba = maps.render(maps.read(*ids[0]))
    x0, y0, x1, y1 = (round(float(v) * TILE) for v in tiles.split(","))
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        sys.exit(f"{tiles} is not inside {name}, which is {width // TILE}x{height // TILE} tiles")
    crop = Image.frombytes("RGBA", (width, height), rgba).convert("RGB").crop((x0, y0, x1, y1))
    scale = max(1, 1000 // max(crop.size))
    return crop.resize((crop.width * scale, crop.height * scale), Image.Resampling.NEAREST)


def data_url(image: Image.Image) -> str:
    png = io.BytesIO()
    image.save(png, "PNG")
    return "data:image/png;base64," + base64.b64encode(png.getvalue()).decode()


def generate(model: str, resolution: str, prompt: str, images: list[Image.Image]) -> tuple[Image.Image, float | None]:
    body = {
        "model": model,
        "prompt": prompt,
        "aspect_ratio": "1:1",
        "resolution": resolution,
        "response_format": "b64_json",
        "input_references": [{"type": "image_url", "image_url": {"url": data_url(i)}} for i in images],
    }
    headers = {
        "Authorization": "Bearer " + os.environ.get("OPENROUTER_API_KEY", "sk-or-from-proxy"),
        "Content-Type": "application/json",
    }
    request = urllib.request.Request(API, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=300) as r:
            answer = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:2000]}")
    picture = Image.open(io.BytesIO(base64.b64decode(answer["data"][0]["b64_json"]))).convert("RGB")
    return picture, (answer.get("usage") or {}).get("cost")


def main() -> int:
    args = parse_args()
    drawing = cut_out(args.rom, args.map, args.tiles)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    drawing.save(args.out)
    print("wrote", args.out)
    if not args.about:
        print("now read it, and say what the building is with --about to get the turnaround")
        return 0
    images = [drawing, Image.open(STYLE).convert("RGB")]
    turnaround, cost = generate(args.model, args.resolution, DESIGN + args.about + SHEET, images)
    path = args.out.with_name(args.out.stem + "_reference.png")
    turnaround.save(path)
    print("wrote", path, f"({args.model}, ${cost:.3f})" if cost is not None else f"({args.model})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
