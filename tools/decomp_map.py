#!/usr/bin/env python3
"""Render a map layout from a pret decomp's own tile data, as the game draws it.

    python3 tools/decomp_map.py POKEEMERALD PetalburgCity OUTDIR [--margin 4] [--scale 4]
        [--screen X,Y]...

The map is drawn from the layout's map.bin and border.bin, the two tilesets' metatiles.bin,
tiles.png (4bpp, indexed) and palettes, with no ROM and no emulator. It is the reference for
modelling a location when there is no screenshot, or when a screenshot can't show the whole
map. Animated tiles (water, flowers) show the frame stored in tiles.png.

Writes to OUTDIR:
  map.png       the layout at 1x, with MARGIN tiles of the border block around it
  map_grid.png  the same at SCALE x with a tile grid, every 5th line darker, and coordinates
  tiles.json    per map tile: metatile id, collision, elevation, behavior and layer type
  metatiles/    every metatile the map uses, at SCALE x (metatile_<hex id>.png)
  screen_X_Y.png  for each --screen: the 240x160 GBA screen with the player on tile (X, Y)

The decomps share these formats; GAMES holds what differs between them (the size of the
primary tileset and the attribute width). Only Emerald has been checked.
"""
import argparse
import json
import os
import re
import sys

import numpy as np
from PIL import Image, ImageDraw

# metatiles and tiles in the primary tileset, palettes it owns, bytes per metatile attribute
GAMES = {
    "pokeemerald": dict(metatiles=512, tiles=512, pals=6, attr_bytes=2),
    "pokeruby": dict(metatiles=512, tiles=512, pals=6, attr_bytes=2),
    "pokefirered": dict(metatiles=640, tiles=640, pals=7, attr_bytes=4),
}
TILE, MT = 8, 16
# The player's tile on the 15x10-tile GBA screen (the camera centres the player's sprite).
SCREEN_TILES, PLAYER_ON_SCREEN = (15, 10), (7, 4)


def find_layout(root, name):
    with open(os.path.join(root, "data/layouts/layouts.json")) as f:
        layouts = json.load(f)["layouts"]
    for lay in layouts:
        if name in (lay.get("id"), lay.get("name"), lay.get("name", "").removesuffix("_Layout"),
                    "LAYOUT_" + name.upper()):
            return lay
    # a map's name (data/maps/<Name>/map.json) names its layout
    path = os.path.join(root, "data/maps", name, "map.json")
    if os.path.exists(path):
        with open(path) as f:
            lid = json.load(f)["layout"]
        return next(lay for lay in layouts if lay.get("id") == lid)
    sys.exit(f"no layout or map called {name}")


def tileset_dir(root, symbol):
    """gTileset_Petalburg -> data/tilesets/secondary/petalburg (by the headers' INCBINs)."""
    short = symbol.removeprefix("gTileset_")
    snake = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", short).lower()
    for kind in ("primary", "secondary"):
        for cand in (short.lower(), snake):
            d = os.path.join(root, "data/tilesets", kind, cand)
            if os.path.isdir(d):
                return d
    sys.exit(f"no tileset directory for {symbol}")


def read_pal(path):
    with open(path) as f:
        lines = f.read().split()
    n = int(lines[2])
    vals = list(map(int, lines[3:3 + 3 * n]))
    return np.array(vals, np.uint8).reshape(n, 3)


def behavior_names(root):
    names, v = {}, 0
    with open(os.path.join(root, "include/constants/metatile_behaviors.h")) as f:
        for m in re.finditer(r"^\s*(MB_\w+)\s*(?:=\s*(\w+))?\s*,", f.read(), re.M):
            if m.group(2):
                v = int(m.group(2), 0)
            names[v] = m.group(1)
            v += 1
    return names


class Tilesets:
    def __init__(self, root, primary, secondary, game):
        g = GAMES[game]
        self.g = g
        pd, sd = tileset_dir(root, primary), tileset_dir(root, secondary)
        self.tiles = np.concatenate([self._tiles(pd, g["tiles"]), self._tiles(sd, None)])
        pals = [read_pal(os.path.join(pd, "palettes", f"{i:02}.pal")) for i in range(g["pals"])]
        pals += [read_pal(os.path.join(sd, "palettes", f"{i:02}.pal")) for i in range(g["pals"], 16)]
        self.pals = np.stack(pals)
        self.metatiles = np.concatenate([self._u16(pd, "metatiles.bin", g["metatiles"] * 8),
                                         self._u16(sd, "metatiles.bin", None)]).reshape(-1, 8)
        dt = "<u2" if g["attr_bytes"] == 2 else "<u4"
        self.attrs = np.concatenate([self._raw(pd, "metatile_attributes.bin", dt, g["metatiles"]),
                                     self._raw(sd, "metatile_attributes.bin", dt, None)])

    @staticmethod
    def _tiles(d, count):
        im = Image.open(os.path.join(d, "tiles.png"))
        if im.mode != "P":
            sys.exit(f"{d}/tiles.png is not an indexed image")
        a = np.asarray(im) & 0xF
        h, w = a.shape
        t = a.reshape(h // TILE, TILE, w // TILE, TILE).swapaxes(1, 2).reshape(-1, TILE, TILE)
        if count is not None:   # pad the primary set so secondary tile ids start where the game's do
            t = np.concatenate([t, np.zeros((max(0, count - len(t)), TILE, TILE), t.dtype)])[:count]
        return t

    @staticmethod
    def _raw(d, name, dt, count):
        a = np.fromfile(os.path.join(d, name), dt)
        if count is not None:
            a = np.concatenate([a, np.zeros(max(0, count - len(a)), a.dtype)])[:count]
        return a

    def _u16(self, d, name, count):
        return self._raw(d, name, "<u2", count)

    def metatile(self, mid):
        """RGBA 16x16 of metatile mid: the bottom layer, then the top layer over it."""
        out = np.zeros((MT, MT, 4), np.uint8)
        if mid >= len(self.metatiles):
            return out
        for layer in (0, 1):
            for k in range(4):
                e = int(self.metatiles[mid, layer * 4 + k])
                tid, hf, vf, pal = e & 0x3FF, e >> 10 & 1, e >> 11 & 1, e >> 12
                if tid >= len(self.tiles):
                    continue
                t = self.tiles[tid]
                if hf:
                    t = t[:, ::-1]
                if vf:
                    t = t[::-1, :]
                rgb = self.pals[pal][t]
                ys, xs = (k // 2) * TILE, (k % 2) * TILE
                block = out[ys:ys + TILE, xs:xs + TILE]
                # colour 0 is transparent; the bottom layer's colour 0 is the backdrop (palette 0, colour 0)
                opaque = t != 0
                if layer == 0:
                    block[...] = np.concatenate([np.broadcast_to(self.pals[0][0], (TILE, TILE, 3)),
                                                 np.full((TILE, TILE, 1), 255, np.uint8)], 2)
                block[opaque, :3] = rgb[opaque]
                block[opaque, 3] = 255
        return out

    def behavior(self, mid):
        return int(self.attrs[mid]) & 0xFF if mid < len(self.attrs) else 0

    def layer_type(self, mid):
        if mid >= len(self.attrs):
            return 0
        a = int(self.attrs[mid])
        return a >> 12 & 0xF if self.g["attr_bytes"] == 2 else a >> 29 & 0x3


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("decomp")
    p.add_argument("map", help="a map (PetalburgCity) or layout (LAYOUT_PETALBURG_CITY) name")
    p.add_argument("out")
    p.add_argument("--game", default=None, help="pokeemerald, pokeruby or pokefirered (default: the decomp's folder name)")
    p.add_argument("--margin", type=int, default=4, help="tiles of border block around the map")
    p.add_argument("--scale", type=int, default=4)
    p.add_argument("--screen", action="append", default=[], help="X,Y: write the GBA screen with the player there")
    a = p.parse_args()
    game = a.game or os.path.basename(os.path.normpath(a.decomp))
    if game not in GAMES:
        sys.exit(f"unknown game {game}; pass --game")
    lay = find_layout(a.decomp, a.map)
    w, h = lay["width"], lay["height"]
    ts = Tilesets(a.decomp, lay["primary_tileset"], lay["secondary_tileset"], game)
    blocks = np.fromfile(os.path.join(a.decomp, lay["blockdata_filepath"]), "<u2").reshape(h, w)
    border = np.fromfile(os.path.join(a.decomp, lay["border_filepath"]), "<u2")
    bw = bh = 2
    if len(border) != 4:   # FireRed's borders can be larger; assume square
        bw = bh = int(len(border) ** 0.5)
    border = border.reshape(bh, bw)
    names = behavior_names(a.decomp)
    os.makedirs(os.path.join(a.out, "metatiles"), exist_ok=True)

    m = a.margin
    W, H = w + 2 * m, h + 2 * m
    cache = {}

    def mt_img(mid):
        if mid not in cache:
            cache[mid] = ts.metatile(mid)
        return cache[mid]

    img = np.zeros((H * MT, W * MT, 4), np.uint8)
    for y in range(-m, h + m):
        for x in range(-m, w + m):
            inside = 0 <= x < w and 0 <= y < h
            b = int(blocks[y, x]) if inside else int(border[y % bh, x % bw])
            img[(y + m) * MT:(y + m + 1) * MT, (x + m) * MT:(x + m + 1) * MT] = mt_img(b & 0x3FF)
    full = Image.fromarray(img, "RGBA").convert("RGB")
    full.save(os.path.join(a.out, "map.png"))

    s = a.scale
    big = full.resize((W * MT * s, H * MT * s), Image.NEAREST)
    d = ImageDraw.Draw(big)
    for i in range(W + 1):
        X = i * MT * s
        dark = (i - m) % 5 == 0
        d.line([(X, 0), (X, H * MT * s)], fill=(0, 0, 0) if dark else (90, 90, 90), width=2 if dark else 1)
    for j in range(H + 1):
        Y = j * MT * s
        dark = (j - m) % 5 == 0
        d.line([(0, Y), (W * MT * s, Y)], fill=(0, 0, 0) if dark else (90, 90, 90), width=2 if dark else 1)
    # the map's edge
    d.rectangle([m * MT * s, m * MT * s, (m + w) * MT * s, (m + h) * MT * s], outline=(255, 0, 0), width=3)
    for x in range(w):
        d.text(((x + m) * MT * s + 4, 2), str(x), fill=(255, 255, 255))
        d.text(((x + m) * MT * s + 4, (H - 1) * MT * s + 2), str(x), fill=(255, 255, 255))
    for y in range(h):
        d.text((4, (y + m) * MT * s + 4), str(y), fill=(255, 255, 255))
        d.text(((W - 1) * MT * s + 4, (y + m) * MT * s + 4), str(y), fill=(255, 255, 255))
    big.save(os.path.join(a.out, "map_grid.png"))

    tiles = []
    for y in range(h):
        row = []
        for x in range(w):
            b = int(blocks[y, x])
            mid = b & 0x3FF
            row.append({"metatile": mid, "collision": b >> 10 & 3, "elevation": b >> 12,
                        "behavior": names.get(ts.behavior(mid), str(ts.behavior(mid))),
                        "layer": ["normal", "covered", "split"][ts.layer_type(mid)] if ts.layer_type(mid) < 3 else ts.layer_type(mid)})
        tiles.append(row)
    with open(os.path.join(a.out, "tiles.json"), "w") as f:
        json.dump({"layout": lay["id"], "size": [w, h], "primary": lay["primary_tileset"],
                   "secondary": lay["secondary_tileset"], "border": border.tolist(), "rows": tiles}, f)
    for mid in sorted({int(b) & 0x3FF for b in blocks.flat} | {int(b) & 0x3FF for b in border.flat}):
        Image.fromarray(mt_img(mid), "RGBA").resize((MT * s, MT * s), Image.NEAREST).save(
            os.path.join(a.out, "metatiles", f"metatile_{mid:03x}.png"))

    sw, sh = SCREEN_TILES
    px, py = PLAYER_ON_SCREEN
    for spec in a.screen:
        x, y = map(int, spec.split(","))
        left, top = x - px + m, y - py + m
        crop = Image.new("RGB", (sw * MT, sh * MT))
        crop.paste(full.crop((left * MT, top * MT, (left + sw) * MT, (top + sh) * MT)))
        crop.save(os.path.join(a.out, f"screen_{x}_{y}.png"))
    print(f"{lay['id']}: {w}x{h} tiles, {len(cache)} metatiles drawn -> {a.out}")


if __name__ == "__main__":
    main()
