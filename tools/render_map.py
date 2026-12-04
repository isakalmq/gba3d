#!/usr/bin/env python3
"""Render an outdoor map from the pokeemerald decomp, the way the GBA draws it.

Reads a map's layout (map.bin), its two tilesets (tiles.png, palettes, metatiles.bin,
metatile_attributes.bin) and its events (map.json), and writes into OUT_DIR:

  <Map>_full.png      the whole map as the game draws it (all layers)
  <Map>_ground.png    only what is drawn under the player (bottom + middle layers)
  <Map>_top.png       only what is drawn over the player (roofs, canopies); transparent elsewhere
  <Map>_grid.png      <Map>_full.png at 3x with tile coordinates, warps (W), people (N), signs (S)
  <Map>.json          the layout as data: per tile its metatile id, collision, elevation, layer
                      type and behavior, plus the warps, people and signs
  metatiles/<id>.png  every metatile the map uses (bottom, top and both), 16x16 at 8x
  <name>.png          with --crop: a part of the map at a scale, for reference (see below)

The images are for modelling reference and are not committed: they are Nintendo's art.
This script is a reader of the decomp, like gen_emerald_data.py is.

    python3 tools/render_map.py /opt/pokeemerald PetalburgCity /tmp/petalburg
    python3 tools/render_map.py /opt/pokeemerald PetalburgCity /tmp/petalburg \
        --crop gym=11,3,18,10@5 --dump 12,4,6,5

--crop NAME=X0,Y0,X1,Y1@SCALE   saves tiles X0..X1 x Y0..Y1 (inclusive) at SCALE x as OUT/NAME.png
--dump X,Y,W,H                  prints the metatile ids of that block as hex rows (to copy into
                                bridge/MapFeatures.cs), with the collision bits of each
--layout-json PATH              writes the map as data for FakeEmerald's demo (bridge/data/): the
                                layout's blocks and border, the metatile behaviors it uses and its people
"""
import argparse
import json
import re
import struct
from pathlib import Path

from PIL import Image, ImageDraw

NUM_TILES_IN_PRIMARY = 512
NUM_METATILES_IN_PRIMARY = 512
NUM_PALS_IN_PRIMARY = 6
NUM_PALS_TOTAL = 13
LAYER_NORMAL, LAYER_COVERED, LAYER_SPLIT = 0, 1, 2


class Tileset:
    """One tileset: its 8x8 tiles (palette indices), 13 palettes' worth of colours, metatiles."""

    def __init__(self, root: Path, symbol: str):
        self.symbol = symbol
        name = symbol.removeprefix("gTileset_")
        graphics = (root / "src/data/tilesets/graphics.h").read_text()
        metatiles = (root / "src/data/tilesets/metatiles.h").read_text()
        # tiles.png and the palettes live in the same folder as the metatiles
        m = re.search(r"gMetatiles_%s\[\]\s*=\s*INCBIN_U16\(\"([^\"]+)/metatiles\.bin\"\)" % name, metatiles)
        if not m:
            raise SystemExit(f"{symbol}: no metatiles in src/data/tilesets/metatiles.h")
        self.dir = root / m.group(1)
        self.primary = "/primary/" in m.group(1)
        self.tiles = Image.open(self.dir / "tiles.png")
        if self.tiles.mode != "P":
            raise SystemExit(f"{self.dir}/tiles.png is not an indexed image")
        self.tile_pixels = self.tiles.load()
        self.tiles_across = self.tiles.width // 8
        self.num_tiles = self.tiles_across * (self.tiles.height // 8)
        self.palettes = {}
        for pal in sorted((self.dir / "palettes").glob("*.pal")):
            lines = pal.read_text().split()
            n = int(lines[2])
            self.palettes[int(pal.stem)] = [tuple(int(v) for v in lines[3 + 3 * i: 6 + 3 * i]) for i in range(n)]
        data = (self.dir / "metatiles.bin").read_bytes()
        self.metatiles = [struct.unpack_from("<8H", data, i * 16) for i in range(len(data) // 16)]
        attrs = (self.dir / "metatile_attributes.bin").read_bytes()
        self.attributes = struct.unpack("<%dH" % (len(attrs) // 2), attrs)

    def pixel(self, tile: int, x: int, y: int) -> int:
        tx, ty = tile % self.tiles_across, tile // self.tiles_across
        return self.tile_pixels[tx * 8 + x, ty * 8 + y]


class Map:
    def __init__(self, root: Path, name: str):
        self.root = root
        info = json.loads((root / f"data/maps/{name}/map.json").read_text())
        self.name, self.info = name, info
        layouts = json.loads((root / "data/layouts/layouts.json").read_text())["layouts"]
        layout = next(l for l in layouts if l["id"] == info["layout"])
        self.width, self.height = layout["width"], layout["height"]
        self.primary = Tileset(root, layout["primary_tileset"])
        self.secondary = Tileset(root, layout["secondary_tileset"])
        raw = (root / layout["blockdata_filepath"]).read_bytes()
        self.blocks = struct.unpack("<%dH" % (len(raw) // 2), raw)
        border = (root / layout["border_filepath"]).read_bytes()
        self.border = struct.unpack("<%dH" % (len(border) // 2), border)

    def block(self, x, y):
        v = self.blocks[y * self.width + x]
        return {"metatile": v & 0x3FF, "collision": (v >> 10) & 3, "elevation": v >> 12}

    def metatile(self, mt: int):
        """(tile entries, attributes, tileset) of a metatile id."""
        if mt < NUM_METATILES_IN_PRIMARY:
            ts, i = self.primary, mt
        else:
            ts, i = self.secondary, mt - NUM_METATILES_IN_PRIMARY
        if i >= len(ts.metatiles):
            return None, 0, ts
        return ts.metatiles[i], ts.attributes[i], ts

    def colour(self, pal: int):
        ts, i = (self.primary, pal) if pal < NUM_PALS_IN_PRIMARY else (self.secondary, pal)
        return ts.palettes[i]

    def draw_tile(self, img, ox, oy, entry):
        """Paint one 8x8 tile entry (tile, flips, palette) onto img at (ox, oy); index 0 is transparent."""
        tile, hflip, vflip, pal = entry & 0x3FF, entry >> 10 & 1, entry >> 11 & 1, entry >> 12
        ts, t = (self.primary, tile) if tile < NUM_TILES_IN_PRIMARY else (self.secondary, tile - NUM_TILES_IN_PRIMARY)
        if t >= ts.num_tiles:
            return
        colours = self.colour(pal)
        px = img.load()
        for y in range(8):
            for x in range(8):
                idx = ts.pixel(t, 7 - x if hflip else x, 7 - y if vflip else y)
                if idx:
                    px[ox + x, oy + y] = colours[idx] + (255,)

    def metatile_layers(self, mt: int):
        """(under, over) 16x16 RGBA images of a metatile, split the way the GBA draws it."""
        entries, attr, _ = self.metatile(mt)
        under = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
        over = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
        if entries is None:
            return under, over
        layer_type = attr >> 12
        bottom, top = entries[:4], entries[4:]
        # SPLIT:   bottom -> BG3 (under the player), top -> BG1 (over)
        # COVERED: bottom -> BG3, top -> BG2: both under the player
        # NORMAL:  bottom -> BG2 (under), top -> BG1 (over)
        under_layers = [bottom, top] if layer_type == LAYER_COVERED else [bottom]
        over_layers = [] if layer_type == LAYER_COVERED else [top]
        for img, layers in ((under, under_layers), (over, over_layers)):
            for layer in layers:
                for i, entry in enumerate(layer):
                    self.draw_tile(img, (i % 2) * 8, (i // 2) * 8, entry)
        return under, over

    def metatile_info(self, mt):
        _, attr, _ = self.metatile(mt)
        return {"behavior": attr & 0xFF, "layer_type": attr >> 12}


def render(m: Map, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    (out / "metatiles").mkdir(exist_ok=True)
    W, H = m.width * 16, m.height * 16
    ground = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    top = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cache = {}
    tiles_json = []
    for y in range(m.height):
        row = []
        for x in range(m.width):
            b = m.block(x, y)
            mt = b["metatile"]
            if mt not in cache:
                cache[mt] = m.metatile_layers(mt)
            under, over = cache[mt]
            ground.alpha_composite(under, (x * 16, y * 16))
            top.alpha_composite(over, (x * 16, y * 16))
            row.append({**b, **m.metatile_info(mt)})
        tiles_json.append(row)
    full = ground.copy()
    full.alpha_composite(top)
    name = m.name
    full.save(out / f"{name}_full.png")
    ground.save(out / f"{name}_ground.png")
    top.save(out / f"{name}_top.png")

    for mt, (under, over) in cache.items():
        both = under.copy()
        both.alpha_composite(over)
        sheet = Image.new("RGBA", (16 * 3, 16), (255, 0, 255, 255))
        for i, im in enumerate((under, over, both)):
            sheet.alpha_composite(im, (i * 16, 0))
        sheet.resize((sheet.width * 8, sheet.height * 8), Image.NEAREST).save(out / "metatiles" / f"{mt:03x}.png")

    # annotated copy: 3x, tile coordinates on the edge, events drawn on top
    S = 3 * 16
    grid = full.resize((W * 3, H * 3), Image.NEAREST).convert("RGB")
    pad = 22
    canvas = Image.new("RGB", (grid.width + pad, grid.height + pad), (30, 30, 30))
    canvas.paste(grid, (pad, pad))
    d = ImageDraw.Draw(canvas)
    for i in range(m.width):
        d.text((pad + i * S + 14, 4), str(i), fill=(255, 255, 255))
        d.line([(pad + i * S, pad), (pad + i * S, canvas.height)], fill=(255, 255, 255, 40), width=1)
    for j in range(m.height):
        d.text((2, pad + j * S + 16), str(j), fill=(255, 255, 255))
        d.line([(pad, pad + j * S), (canvas.width, pad + j * S)], fill=(255, 255, 255, 40), width=1)

    def mark(x, y, label, colour):
        x0, y0 = pad + x * S, pad + y * S
        d.rectangle([x0 + 1, y0 + 1, x0 + S - 2, y0 + S - 2], outline=colour, width=2)
        d.text((x0 + 4, y0 + 4), label, fill=colour)

    events = {"warps": [], "people": [], "signs": []}
    for w in m.info.get("warp_events", []):
        mark(w["x"], w["y"], "W", (255, 60, 60))
        events["warps"].append({"x": w["x"], "y": w["y"], "to": w["dest_map"]})
    for o in m.info.get("object_events", []):
        mark(o["x"], o["y"], "N", (255, 255, 0))
        events["people"].append({"x": o["x"], "y": o["y"], "gfx": o["graphics_id"], "script": o["script"]})
    for s in m.info.get("bg_events", []):
        if "x" in s:
            mark(s["x"], s["y"], "S", (80, 200, 255))
            events["signs"].append({"x": s["x"], "y": s["y"], "type": s.get("type"), "script": s.get("script")})
    canvas.save(out / f"{name}_grid.png")

    (out / f"{name}.json").write_text(json.dumps({
        "map": m.info["id"], "width": m.width, "height": m.height,
        "primary_tileset": m.primary.symbol, "secondary_tileset": m.secondary.symbol,
        "tiles": tiles_json, "border": list(m.border),
        "connections": m.info.get("connections", []), **events,
    }))
    print(f"{name}: {m.width}x{m.height} tiles, {len(cache)} metatiles -> {out}")


def layout_json(m: Map, path: Path):
    """The layout as FakeEmerald's demo reads it: blocks as in map.bin, the behaviors of the
    metatiles used, and the people (where they stand, which sprite)."""
    used = sorted({b & 0x3FF for b in m.blocks} | {b & 0x3FF for b in m.border})
    people = [{"x": o["x"], "y": o["y"], "gfx": o["graphics_id"], "wander": "WANDER" in o["movement_type"],
               "script": o["script"]} for o in m.info.get("object_events", [])]
    path.write_text(json.dumps({
        "map": m.info["id"], "width": m.width, "height": m.height,
        "primary_tileset": m.primary.symbol, "secondary_tileset": m.secondary.symbol,
        "blocks": list(m.blocks), "border": list(m.border),
        "behaviors": {str(mt): m.metatile_info(mt)["behavior"] for mt in used if m.metatile_info(mt)["behavior"]},
        "people": people,
    }, separators=(",", ":")) + "\n")
    print(f"wrote {path}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("decomp", type=Path, help="a pokeemerald checkout")
    ap.add_argument("map", help="map folder name, e.g. PetalburgCity")
    ap.add_argument("out", type=Path)
    ap.add_argument("--crop", action="append", default=[], metavar="NAME=X0,Y0,X1,Y1@SCALE")
    ap.add_argument("--dump", action="append", default=[], metavar="X,Y,W,H")
    ap.add_argument("--layout-json", type=Path, metavar="PATH")
    args = ap.parse_args()
    m = Map(args.decomp, args.map)
    if args.layout_json:
        layout_json(m, args.layout_json)
    render(m, args.out)
    full = Image.open(args.out / f"{args.map}_full.png")
    for spec in args.crop:
        name, rest = spec.split("=")
        box, scale = rest.split("@")
        x0, y0, x1, y1 = (int(v) for v in box.split(","))
        im = full.crop((x0 * 16, y0 * 16, (x1 + 1) * 16, (y1 + 1) * 16))
        im = im.resize((im.width * int(scale), im.height * int(scale)), Image.NEAREST)
        im.save(args.out / f"{name}.png")
        print(f"{name}: {im.width}x{im.height}")
    for spec in args.dump:
        x, y, w, h = (int(v) for v in spec.split(","))
        print(f"metatiles at ({x}, {y}), {w}x{h}:")
        for j in range(y, y + h):
            print("  { " + ", ".join(f"0x{m.block(i, j)['metatile']:03X}" for i in range(x, x + w)) + " },   // collision "
                  + "".join(str(m.block(i, j)["collision"]) for i in range(x, x + w)))


if __name__ == "__main__":
    main()
