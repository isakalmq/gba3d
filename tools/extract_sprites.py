#!/usr/bin/env python3
"""Extract the overworld sprite sheets of the characters on some maps from a pokeemerald
checkout, coloured with the palette the game loads for them.

    python tools/extract_sprites.py POKEEMERALD_DIR [-m MAP_PREFIX ...] [-o build/sprites]

Defaults to every LittlerootTown* map. For each object event on those maps it follows the
decomp's own tables:

    map.json graphics_id -> object_event_graphics_info_pointers.h -> GraphicsInfo
      .paletteTag -> event_object_movement.c (sObjectEventSpritePalettes) -> .pal
      .images     -> object_event_pic_tables.h -> object_event_graphics.h -> .png

and writes the whole sheet as an RGBA PNG (index 0 transparent), laid out as a 3x3 grid
per 9-frame gait: rows down/up/left, columns standing/step 1/step 2, plus `sheets.json`
describing each sheet's frame size and frame count. Non-characters (trucks, item balls,
dolls, berry trees) are skipped. OBJ_EVENT_GFX_VAR_0 on Littleroot maps is the rival, so
both rivals are written; the player sheets are added too.

The output is Nintendo artwork taken from the decomp: keep it out of the repository
(build/ is ignored).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from PIL import Image

# Not characters, though they are object events.
SKIP = re.compile(
    r"TRUCK|ITEM_BALL|DOLL|CUSHION|BERRY_TREE|BREAKABLE_ROCK|PUSHABLE_BOULDER"
    r"|CUTTABLE_TREE|MART_EMPLOYEE_NONE|BIRTH_ISLAND|STONE|BALL|SIGN"
)
# VAR gfx resolved by scripts at run time; on Littleroot maps VAR_0 is the rival.
VAR_GFX = {"OBJ_EVENT_GFX_VAR_0": ["OBJ_EVENT_GFX_RIVAL_BRENDAN_NORMAL", "OBJ_EVENT_GFX_RIVAL_MAY_NORMAL"]}
EXTRA = ["OBJ_EVENT_GFX_BRENDAN_NORMAL", "OBJ_EVENT_GFX_MAY_NORMAL"]


def read(root: Path, rel: str) -> str:
    return (root / rel).read_text()


def load_pal(path: Path) -> list[tuple[int, int, int]]:
    lines = path.read_text().split()
    n = int(lines[2])
    nums = list(map(int, lines[3 : 3 + 3 * n]))
    return [tuple(nums[i : i + 3]) for i in range(0, 3 * n, 3)]


class Decomp:
    def __init__(self, root: Path):
        self.root = root
        ptrs = read(root, "src/data/object_events/object_event_graphics_info_pointers.h")
        self.info_of = dict(re.findall(r"\[(OBJ_EVENT_GFX_\w+)\]\s*=\s*&(\w+)", ptrs))
        info = read(root, "src/data/object_events/object_event_graphics_info.h")
        self.infos = {
            m.group(1): m.group(2) for m in re.finditer(r"(gObjectEventGraphicsInfo_\w+)\s*=\s*\{(.*?)\};", info, re.S)
        }
        self.pic_tables = {
            m.group(1): m.group(2)
            for m in re.finditer(
                r"(sPicTable_\w+)\[\]\s*=\s*\{(.*?)\};",
                read(root, "src/data/object_events/object_event_pic_tables.h"),
                re.S,
            )
        }
        gfx = read(root, "src/data/object_events/object_event_graphics.h")
        self.files = dict(re.findall(r"(gObjectEvent(?:Pic|Pal)_\w+)\[\]\s*=\s*\w+\(\"([^\"]+)\"", gfx))
        mov = read(root, "src/event_object_movement.c")
        self.pal_of_tag = {
            tag: sym for sym, tag in re.findall(r"\{(gObjectEventPal_\w+),\s*(OBJ_EVENT_PAL_TAG_\w+)\}", mov)
        }

    def field(self, body: str, name: str) -> str:
        return re.search(rf"\.{name}\s*=\s*([^,]+),", body).group(1).strip()

    def sheet(self, gfx_id: str) -> dict:
        info_name = self.info_of[gfx_id]
        body = self.infos[info_name]
        width, height = int(self.field(body, "width")), int(self.field(body, "height"))
        pal_path = self.files[self.pal_of_tag[self.field(body, "paletteTag")]]
        table = self.pic_tables[self.field(body, "images")]
        frames = re.findall(r"overworld_frame\((\w+),\s*\d+,\s*\d+,\s*(\d+)\)", table)
        return {
            "gfx": gfx_id,
            "info": info_name,
            "pal": pal_path,
            "width": width,
            "height": height,
            "frames": [{"png": self.files[p], "index": int(i)} for p, i in frames],
        }


# A standard overworld pic table holds 9 frames per gait: face down, up, left, then two
# step frames each for down, up and left (right is left mirrored). In the grid each such
# group is a 3x3 block, one row per direction (down, up, left) and the columns standing,
# step 1, step 2; frame -> (column, row) within the block.
BLOCK = [(0, 0), (0, 1), (0, 2), (1, 0), (2, 0), (1, 1), (2, 1), (1, 2), (2, 2)]


def grid_cells(n: int) -> list[tuple[int, int]]:
    """(column, row) of each of n frames: 3x3 blocks stacked downwards (the player's walk
    block above its run block), or 3 to a row in table order when n isn't a multiple of 9."""
    if n % 9 == 0:
        return [(c, r + 3 * (i // 9)) for i in range(n) for c, r in [BLOCK[i % 9]]]
    return [(i % 3, i // 3) for i in range(n)]


def render(root: Path, s: dict) -> Image.Image:
    """The sheet laid out by grid_cells; the layout is recorded in s["grid"]."""
    pal = load_pal(root / s["pal"].replace(".gbapal", ".pal"))
    flat = [c for rgb in pal for c in rgb]
    w, h = s["width"], s["height"]
    cells = grid_cells(len(s["frames"]))
    cols, rows = max(c for c, _ in cells) + 1, max(r for _, r in cells) + 1
    sheet = Image.new("RGBA", (w * cols, h * rows), (0, 0, 0, 0))
    cache: dict[str, Image.Image] = {}
    for n, f in enumerate(s["frames"]):
        if f["png"] not in cache:
            src = Image.open(root / f["png"])
            if src.mode != "P":
                raise ValueError(f"{f['png']} is not indexed")
            img = src.copy()
            img.putpalette(flat + [0] * (768 - len(flat)))
            rgba = img.convert("RGBA")
            idx = src.tobytes()  # raw palette indices; index 0 is transparent
            rgba.putalpha(Image.frombytes("L", src.size, bytes(0 if i == 0 else 255 for i in idx)))
            cache[f["png"]] = rgba
        src = cache[f["png"]]
        per_row = src.size[0] // w
        x, y = (f["index"] % per_row) * w, (f["index"] // per_row) * h
        col, row = cells[n]
        sheet.paste(src.crop((x, y, x + w, y + h)), (col * w, row * h))
    s["grid"] = {"columns": cols, "rows": rows, "cells": [list(c) for c in cells]}
    return sheet


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("decomp", type=Path)
    ap.add_argument("-m", "--map", action="append", help="map folder prefix (default LittlerootTown)")
    ap.add_argument("-o", "--out", type=Path, default=Path("build/sprites"))
    args = ap.parse_args()
    root, prefixes = args.decomp, args.map or ["LittlerootTown"]
    d = Decomp(root)

    gfx_maps: dict[str, list[str]] = {}
    for mapdir in sorted((root / "data/maps").iterdir()):
        if not (mapdir / "map.json").is_file() or not any(mapdir.name.startswith(p) for p in prefixes):
            continue
        for o in json.loads((mapdir / "map.json").read_text()).get("object_events", []):
            g = o.get("graphics_id", "")
            for gid in VAR_GFX.get(g, [g]):
                if gid.startswith("OBJ_EVENT_GFX_VAR_") or SKIP.search(gid):
                    continue
                gfx_maps.setdefault(gid, [])
                if mapdir.name not in gfx_maps[gid]:
                    gfx_maps[gid].append(mapdir.name)
    for gid in EXTRA:
        gfx_maps.setdefault(gid, ["(player)"])

    args.out.mkdir(parents=True, exist_ok=True)
    index = []
    for gid, maps in sorted(gfx_maps.items()):
        s = d.sheet(gid)
        if not s["frames"]:
            print(f"skipping {gid}: no frames", file=sys.stderr)
            continue
        name = gid.removeprefix("OBJ_EVENT_GFX_").lower()
        img = render(root, s)
        img.save(args.out / f"{name}.png")
        s.update(name=name, file=f"{name}.png", maps=maps, sheet_size=list(img.size), frame_count=len(s["frames"]))
        index.append(s)
        print(
            f"{name:28} {img.size[0]:3}x{img.size[1]:<3} ({s['grid']['columns']}x{s['grid']['rows']}) {s['frame_count']:2} frames  {', '.join(sorted({f['png'].rsplit('/', 1)[1] for f in s['frames']}))}"
        )
    (args.out / "sheets.json").write_text(json.dumps(index, indent=2) + "\n")

    # One overview: every sheet stacked, scaled 4x, for eyeballing.
    scale, gap = 4, 4
    per_row = 5
    cw = max(s["sheet_size"][0] for s in index) + gap
    rows = [index[i : i + per_row] for i in range(0, len(index), per_row)]
    heights = [max(s["sheet_size"][1] for s in r) + gap for r in rows]
    w, h = cw * per_row, sum(heights)
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    y = 0
    for r, rh in zip(rows, heights):
        for i, s in enumerate(r):
            ov.paste(Image.open(args.out / s["file"]), (i * cw, y))
        y += rh
    ov.resize((w * scale, h * scale), Image.NEAREST).save(args.out / "_overview.png")
    print(f"wrote {len(index)} sheets to {args.out}")


if __name__ == "__main__":
    main()
