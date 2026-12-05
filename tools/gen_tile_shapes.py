#!/usr/bin/env python3
"""Generate bridge/data/shapes_bpee.json: which metatiles draw cliffs, and which way is up.

    python3 tools/gen_tile_shapes.py POKEEMERALD [-o OUT]
    python3 tools/gen_tile_shapes.py POKEEMERALD --sheet TILESET OUT.png [--secondary TILESET]

The GBA map has no heights: Emerald's per-tile "elevation" is a collision layer (a whole
mountain route can be elevation 3), and the height is painted into the tiles. The bridge's
MapShape works heights out from the cliffs drawn on the map, so it needs to know, per
metatile, whether it is a cliff and on which side the higher ground lies. That is this table.

Labels come from tools/tile_shapes/bpee.json (hand-checked), on top of a classifier for
tilesets marked "auto". The classifier reads a metatile's pixels in the General tileset's
rock palette (palette 3): plateau top (light), cliff face (dark) and the grey outline drawn
where a face meets lower ground. A face's higher side is opposite its outline or the ground
showing at its edges; a mostly-top tile with ground at an edge is a rim. --sheet renders a
tileset's labelled tiles to check them by eye.

Needs Pillow and a pokeemerald checkout (data/tilesets/*/*/{tiles.png,palettes,metatiles.bin}).
The rock palette and the label file are Emerald's; another game brings its own of both.
"""
import argparse
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
LABELS = ROOT / "tools/tile_shapes/bpee.json"
PRIMARY = "gTileset_General"
ROCK_PAL = 3
# rock palette indices: plateau top, mid tone, cliff face (and dark holes), grey outline
CAT = {9: "T", 10: "T", 11: "T", 12: "M", 13: "F", 14: "F", 8: "F", 5: "O"}
OPP = {"N": "S", "S": "N", "W": "E", "E": "W"}


def tileset_dir(root: Path, sym: str) -> Path:
    name = re.sub(r"(?<!^)(?=[A-Z])", "_", sym.removeprefix("gTileset_")).lower()
    for kind in ("primary", "secondary"):
        if (root / "data/tilesets" / kind / name).is_dir():
            return root / "data/tilesets" / kind / name
    raise SystemExit(f"{sym}: no data/tilesets/*/{name} in {root}")


def u16s(path: Path) -> list[int]:
    b = path.read_bytes()
    return [b[i] | b[i + 1] << 8 for i in range(0, len(b) - 1, 2)]


def palettes(d: Path) -> list[list[tuple[int, int, int]]]:
    out = []
    for i in range(16):
        p = d / "palettes" / f"{i:02}.pal"
        rows = p.read_text().split("\n")[3:19] if p.exists() else []
        out.append([tuple(map(int, r.split())) for r in rows if r.strip()] or [(255, 0, 255)] * 16)
    return out


class Tilesets:
    """A primary and secondary tileset as the game combines them: tiles and metatiles 0-511
    from the primary, 512+ from the secondary; palettes 0-5 from the primary, 6-12 from the
    secondary."""

    def __init__(self, root: Path, secondary: str | None):
        pd = tileset_dir(root, PRIMARY)
        sd = tileset_dir(root, secondary) if secondary else None
        self.tiles = [Image.open(pd / "tiles.png"), Image.open(sd / "tiles.png") if sd else None]
        self.meta = [u16s(pd / "metatiles.bin"), u16s(sd / "metatiles.bin") if sd else []]
        pp = palettes(pd)
        sp = palettes(sd) if sd else pp
        self.pal = pp[:6] + sp[6:13] + pp[13:]

    def count(self, secondary: bool) -> int:
        return len(self.meta[secondary]) // 8

    def _tile(self, idx: int):
        src = self.tiles[idx >= 512]
        i = idx % 512
        if src is None:
            return None
        w = src.width // 8
        if i >= w * (src.height // 8):
            return None
        return src.crop(((i % w) * 8, (i // w) * 8, (i % w) * 8 + 8, (i // w) * 8 + 8))

    def pixels(self, mt: int):
        """16x16 of (palette, colour index) as drawn, top layer over bottom."""
        m = self.meta[mt >= 512]
        i = mt % 512
        g = [[(0, 0)] * 16 for _ in range(16)]
        for layer in range(2):
            for k in range(4):
                e = m[8 * i + 4 * layer + k]
                t = self._tile(e & 0x3FF)
                if t is None:
                    continue
                px = t.load()
                for y in range(8):
                    for x in range(8):
                        c = px[x, y] & 15
                        if c == 0 and layer:
                            continue
                        sx = 7 - x if e & 0x400 else x
                        sy = 7 - y if e & 0x800 else y
                        g[(k // 2) * 8 + sy][(k % 2) * 8 + sx] = (e >> 12, c)
        return g

    def image(self, mt: int) -> Image.Image:
        img = Image.new("RGB", (16, 16))
        for y, row in enumerate(self.pixels(mt)):
            for x, (p, c) in enumerate(row):
                img.putpixel((x, y), self.pal[p][c] if c < len(self.pal[p]) else (0, 0, 0))
        return img


def compass(dirs: set[str]) -> str:
    """{'N', 'E'} -> 'NE'."""
    return "".join(d for d in "NS" if d in dirs) + "".join(d for d in "EW" if d in dirs)


def classify(ts: Tilesets, mt: int) -> str | None:
    g = [[CAT.get(c, ".") if p == ROCK_PAL else "." for p, c in row] for row in ts.pixels(mt)]
    flat = [c for row in g for c in row]
    if sum(c != "." for c in flat) < 96:
        return None

    def edge(side: str, w: int = 3) -> float:
        cells = [g[y][x] for y in range(16) for x in range(16)
                 if {"N": y < w, "S": y >= 16 - w, "W": x < w, "E": x >= 16 - w}[side]]
        return sum(c in ".O" for c in cells) / len(cells)

    low = {s for s in "NSWE" if edge(s) > 0.35}            # ground or outline along that edge
    face, top = flat.count("F") + flat.count("O"), flat.count("T")
    if top > 1.3 * face:
        up = {OPP[s] for s in low}
        # opposite sides both low: a lone bump, not an edge
        return "top" if not up or up >= {"N", "S"} or up >= {"E", "W"} else "rim " + compass(up)
    up = {OPP[s] for s in low if s != "N"}                 # faces don't drop to the north
    if up >= {"E", "W"}:
        up = set()
    return "face " + (compass(up) or "N")


def build(root: Path) -> dict:
    labels = json.loads(LABELS.read_text())["tilesets"]
    out = {}
    for sym, spec in labels.items():
        secondary = sym != PRIMARY
        ts = Tilesets(root, sym if secondary else None)
        tiles: dict[int, str] = {}
        if spec.get("auto"):
            for i in range(ts.count(secondary)):
                mt = i + 512 * secondary
                if (lab := classify(ts, mt)) is not None:
                    tiles[mt] = lab
        for k, v in spec.get("tiles", {}).items():
            mt = int(k, 16)
            if v == "none":
                tiles.pop(mt, None)
            else:
                tiles[mt] = v
        out[sym] = {f"{mt:03X}": tiles[mt] for mt in sorted(tiles)}
    return out


def sheet(root: Path, sym: str, secondary: str | None, path: Path) -> None:
    ts = Tilesets(root, secondary)
    table = build(root).get(sym, {})
    ids = sorted(int(k, 16) for k in table)
    S, cols = 5, 10
    rows = max(1, (len(ids) + cols - 1) // cols)
    out = Image.new("RGB", (cols * (16 * S + 6), rows * (16 * S + 18)), (60, 0, 60))
    dr = ImageDraw.Draw(out)
    for j, mt in enumerate(ids):
        x, y = (j % cols) * (16 * S + 6), (j // cols) * (16 * S + 18)
        out.paste(ts.image(mt).resize((16 * S, 16 * S), Image.NEAREST), (x, y + 16))
        dr.text((x + 2, y + 2), f"{mt:03X} {table[f'{mt:03X}']}", fill=(255, 255, 0))
    out.save(path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("decomp", type=Path)
    ap.add_argument("-o", "--out", type=Path, default=ROOT / "bridge/data/shapes_bpee.json")
    ap.add_argument("--sheet", nargs=2, metavar=("TILESET", "PNG"), help="render a tileset's labels for review")
    ap.add_argument("--secondary", help="with --sheet on the General tileset: the secondary to take palettes from")
    a = ap.parse_args()
    if a.sheet:
        sym, png = a.sheet
        sheet(a.decomp, sym, a.secondary if sym == PRIMARY else sym, Path(png))
        return
    data = {
        "game_code": "BPEE",
        "about": "metatile -> '<face|rim|top|stairs> <direction of the higher ground>', by tileset; "
                 "generated by tools/gen_tile_shapes.py from tools/tile_shapes/bpee.json",
        "tilesets": build(a.decomp),
    }
    a.out.write_text(json.dumps(data, indent=1) + "\n")
    print(f"wrote {a.out}: " + ", ".join(f"{k.removeprefix('gTileset_')} {len(v)}" for k, v in data["tilesets"].items()))


if __name__ == "__main__":
    main()
