#!/usr/bin/env python3
"""Draws a turnaround (front, side, from above, top) of a building from its drawing in the game, as a
reference for modelling it. The images are made by a model on OpenRouter, about $0.01 each.

    # 1. cut the building out of its map, enlarged, and read it (X0,Y0,X1,Y1 in tiles)
    python3 tools/blender/building_reference.py ROUTE111 28,105,35,114 $SCRATCH/trainer_hill.png

    # 2. say what the drawing shows, and get the turnaround in $SCRATCH/trainer_hill_reference.png
    python3 tools/blender/building_reference.py ROUTE111 28,105,35,114 $SCRATCH/trainer_hill.png \\
        --roof "flat and level. The white rim, the panels and the green crystal lie on it" \\
        --walls "turquoise with white bays at the sides and slanting blue windows" \\
        --doors "none visible" --hidden "the foot of the walls, behind rocks. Leave the rocks out"

    --model ID    another image model on OpenRouter, such as google/gemini-nano-banana-3 (about $0.06)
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

# Learnt by trying it on several buildings: without the lines on the roof the models take a flat roof for a
# sloped sign on the front, and without the one on pixels they build the drawing's square steps.
DRAWING = (
    "The image is the original pixel drawing of a building in a Game Boy Advance game, enlarged. "
    "Design a 3D model of that building with clean shapes, matte solid colours and soft light.\n"
    "- Do not copy the pixels literally. Square steps, jagged edges, dark outlines and patches of light or shadow "
    "come from the low resolution: they are not shapes. Work out the real form they stand for.\n"
    "- The drawing looks down from the front, so the roof is drawn above the front wall and is seen from above. "
    "What is drawn on the roof lies on the roof: it is not a sign or a wall standing up at the front.\n"
    "- Roofs are generally symmetric, and either flat or gabled. The back half of a gabled roof mirrors the front "
    "half, with the ridge in the middle of the building.\n"
    "- Keep the proportions, the colours, and the number and place of the doors, windows and ornaments. "
    "Do not add a door, a window or an ornament that is not in the drawing. Keep the sides and the back plain.\n"
)
SHEET = (
    "Make a model sheet with four views of the same building at the same scale, in a 2x2 grid: front at eye level, "
    "side at eye level, three-quarter from above, and straight down from the top. All views show the same building "
    "with matching details. Only the building, without ground, plants or rocks. "
    "Plain light grey background, no text, no labels, no pixel art."
)


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("map", help="the map's name, as in bpee.json (ROUTE111)")
    ap.add_argument("tiles", help="X0,Y0,X1,Y1 in map tiles; fractions are allowed")
    ap.add_argument("out", type=Path, help="where the enlarged drawing goes (.png)")
    for part in ("roof", "walls", "doors", "hidden"):
        ap.add_argument(f"--{part}", help=f"what the drawing shows: {part}")
    ap.add_argument("--model", default="meta/muse-image-2")
    ap.add_argument("--rom", type=Path, default=ROOT / "build/emerald.gba")
    args = ap.parse_args()
    given = [p for p in ("roof", "walls", "doors", "hidden") if getattr(args, p)]
    if given and len(given) < 4:
        ap.error("describe all four: --roof, --walls, --doors and --hidden (say 'nothing' where that is so)")
    return args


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


def generate(model: str, prompt: str, drawing: Image.Image) -> tuple[Image.Image, float | None]:
    body = {
        "model": model,
        "prompt": prompt,
        "aspect_ratio": "1:1",
        "response_format": "b64_json",
        "input_references": [{"type": "image_url", "image_url": {"url": data_url(drawing)}}],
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
    if not args.roof:
        print("now read it, and describe it with --roof, --walls, --doors and --hidden to get the turnaround")
        return 0
    prompt = DRAWING + f"This building:\n- Roof: {args.roof}\n- Walls: {args.walls}\n- Doors: {args.doors}\n"
    prompt += f"- Hidden in the drawing: {args.hidden}\n" + SHEET
    turnaround, cost = generate(args.model, prompt, drawing)
    path = args.out.with_name(args.out.stem + "_reference.png")
    turnaround.save(path)
    print("wrote", path, f"({args.model}, ${cost:.3f})" if cost is not None else f"({args.model})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
