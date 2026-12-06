#!/usr/bin/env python3
"""Generate bridge/data/tiles_bpee.json from the tile-class rules and the pokeemerald decomp.

    python tools/gen_tile_classes.py POKEEMERALD_DIR [--rules tools/tile_classes/bpee.json]
        [-o bridge/data/tiles_bpee.json] [--preview DIR [--maps LittlerootTown,Route101,...]]

The rules (tools/tile_classes/bpee.json, written by hand) say what each 8x8 GBA tile of a
tileset shows. This expands them over every metatile of those tilesets into one class per
metatile quadrant (an 8x8 tile of the metatile's 16x16), which the bridge reads at runtime
(Emerald.Bridge.TileClasses, GroundMap). It prints, for every layout that uses only
classified tilesets, how many of its quadrants are still unknown, and the tiles behind them.

--preview writes, per map, the map as the game draws it beside the same map coloured by
class (needs Pillow): the way to check and iterate on the rules.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TILES_IN_PRIMARY = METATILES_IN_PRIMARY = 512
PALS_IN_PRIMARY = 6
# preview colours per class name
COLOURS = {
    "unknown": (255, 0, 255), "covered": (90, 90, 90), "grass": (60, 170, 70), "tall_grass": (20, 100, 40),
    "path": (230, 220, 150), "dirt": (190, 120, 50), "sand": (250, 240, 180), "water": (40, 110, 230),
}


def parse_tiles(specs: list[str]) -> list[tuple[int, int | None]]:
    """'0x10-0x11', '0x0C8/1' -> [(tile, palette or None)]."""
    out = []
    for s in specs:
        m = re.fullmatch(r"(0x[0-9A-Fa-f]+)(?:-(0x[0-9A-Fa-f]+))?(?:/(\d+))?", s)
        if not m:
            raise SystemExit(f"bad tile spec {s!r}")
        a = int(m[1], 16)
        b = int(m[2], 16) if m[2] else a
        pal = int(m[3]) if m[3] else None
        out += [(t, pal) for t in range(a, b + 1)]
    return out


def owns(tileset: dict, tile: int) -> bool:
    secondary = "primary" in tileset
    return (tile >= TILES_IN_PRIMARY) == secondary


def tile_table(rules: dict, section: dict, tilesets: dict) -> dict[tuple[str, int, int | None], str]:
    """{(tileset, tile, palette|None): class} from a {tileset: {class: [specs]}} section."""
    out: dict[tuple[str, int, int | None], str] = {}
    for ts, classes in section.items():
        if ts not in tilesets:
            raise SystemExit(f"unknown tileset {ts}")
        for cls, specs in classes.items():
            if cls.startswith("_"):
                continue
            for t, p in parse_tiles(specs):
                if not owns(tilesets[ts], t):
                    raise SystemExit(f"{ts}: tile {t:#05x} belongs to the other tileset of the pair")
                if (ts, t, p) in out:
                    raise SystemExit(f"{ts}: tile {t:#05x} listed twice ({out[(ts, t, p)]}, {cls})")
                out[(ts, t, p)] = cls
    return out


def load_metatiles(path: Path) -> list[tuple[int, ...]]:
    b = path.read_bytes()
    v = struct.unpack(f"<{len(b) // 2}H", b)
    return [v[i:i + 8] for i in range(0, len(v), 8)]


class Pair:
    """A secondary tileset with its primary (or a primary alone), as the game loads them."""

    def __init__(self, decomp: Path, tilesets: dict, primary: str, secondary: str | None):
        self.names = (primary, secondary)
        self.metatiles = load_metatiles(decomp / tilesets[primary]["path"] / "metatiles.bin")
        self.metatiles += [(0,) * 8] * (METATILES_IN_PRIMARY - len(self.metatiles))
        if secondary:
            self.metatiles += load_metatiles(decomp / tilesets[secondary]["path"] / "metatiles.bin")

    def owner(self, tile: int) -> str | None:
        return self.names[0] if tile < TILES_IN_PRIMARY else self.names[1]


def classify(pair: Pair, mt: int, layer: dict, shows: dict, stands: dict, unknown: Counter) -> list[str]:
    """The ground classes of metatile mt's four quadrants."""
    owner = pair.names[0] if mt < METATILES_IN_PRIMARY else pair.names[1]
    local = f"{mt % METATILES_IN_PRIMARY + (0 if mt < METATILES_IN_PRIMARY else METATILES_IN_PRIMARY):#05x}"
    fixed = layer.get("metatiles", {}).get(owner, {}).get(local)
    if fixed:
        return list(fixed)

    def look(table, entry):
        t, p = entry & 0x3FF, entry >> 12
        ts = pair.owner(t)
        return table.get((ts, t, p)) or table.get((ts, t, None))

    out = []
    m = pair.metatiles[mt]
    for q in range(4):
        bottom, top = m[q], m[4 + q]
        cls = look(shows, top) if top & 0x3FF else None   # a top-layer tile that shows ground covers the bottom
        cls = cls or look(shows, bottom) or look(stands, bottom)
        if cls is None:
            cls = "unknown"
            unknown[(pair.owner(bottom & 0x3FF), bottom & 0x3FF, bottom >> 12)] += 1
        out.append(cls)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("decomp", type=Path)
    ap.add_argument("--rules", type=Path, default=ROOT / "tools/tile_classes/bpee.json")
    ap.add_argument("-o", "--out", type=Path, default=ROOT / "bridge/data/tiles_bpee.json")
    ap.add_argument("--preview", type=Path, help="write a preview image per map here")
    ap.add_argument("--maps", default="LittlerootTown,Route101,OldaleTown",
                    help="layouts to preview (folder names under data/layouts)")
    args = ap.parse_args()

    rules = json.loads(args.rules.read_text())
    tilesets = rules["tilesets"]
    layer = rules["ground"]
    letters = {name: letter for letter, name in layer["classes"].items()}
    shows = tile_table(rules, layer["shows"], tilesets)
    stands = tile_table(rules, layer["stands_on"], tilesets)
    for cls in set(shows.values()) | set(stands.values()):
        if cls not in letters:
            raise SystemExit(f"class {cls} is not in ground.classes")

    pairs: dict[str, Pair] = {}
    table: dict[str, list[str]] = {}
    unknown = Counter()
    for name, ts in tilesets.items():
        primary = ts.get("primary")
        pair = Pair(args.decomp, tilesets, primary or name, name if primary else None)
        pairs[name] = pair
        rng = range(METATILES_IN_PRIMARY, len(pair.metatiles)) if primary else range(len(pair.metatiles))
        rows = []
        for mt in rng:
            rows.append("".join(letters[c] for c in classify(pair, mt, layer, shows, stands, unknown)))
        table[name] = rows

    out = {
        "_doc": "Generated by tools/gen_tile_classes.py from tools/tile_classes/bpee.json and the "
                "pokeemerald decomp; regenerate it, don't edit it. Per tileset, one string per metatile "
                "(a secondary tileset's first is metatile 0x200): its quadrants' classes, top-left, "
                "top-right, bottom-left, bottom-right.",
        "ground": {"classes": layer["classes"], "tilesets": table},
    }
    args.out.write_text(json.dumps(out, indent=1) + "\n")
    print(f"wrote {args.out}: " + ", ".join(f"{n} {len(r)} metatiles" for n, r in table.items()))

    # coverage: every layout whose tilesets are all classified
    layouts = json.loads((args.decomp / "data/layouts/layouts.json").read_text())["layouts"]
    for lay in layouts:
        if not lay or lay.get("secondary_tileset") not in pairs or lay["primary_tileset"] not in tilesets:
            continue
        pair = pairs[lay["secondary_tileset"]]
        blocks = load_blocks(args.decomp / lay["blockdata_filepath"])
        counts = Counter()
        missing = Counter()
        for b in blocks:
            mt = b & 0x3FF
            for c in classify(pair, mt, layer, shows, stands, missing):
                counts[c] += 1
        total = sum(counts.values())
        line = f"  {lay['name'][:-7]:<28} unknown {counts['unknown']:4}/{total}"
        if missing:
            line += "  tiles " + " ".join(f"{t:#05x}/{p}" for (_, t, p), _ in missing.most_common(8))
        print(line)

    if args.preview:
        args.preview.mkdir(parents=True, exist_ok=True)
        by_folder = {Path(l["blockdata_filepath"]).parent.name: l for l in layouts if l}
        for folder in args.maps.split(","):
            lay = by_folder[folder]
            preview(args.decomp, tilesets, pairs[lay["secondary_tileset"]], lay, layer, shows, stands,
                    args.preview / f"{folder}_ground.png")


def load_blocks(path: Path) -> list[int]:
    b = path.read_bytes()
    return list(struct.unpack(f"<{len(b) // 2}H", b))


def preview(decomp: Path, tilesets: dict, pair: Pair, lay: dict, layer, shows, stands, path: Path) -> None:
    from PIL import Image, ImageDraw

    def pal(p: Path):
        lines = p.read_text().split("\n")[3:19]
        return [tuple(int(v) for v in x.split()) for x in lines]

    def tiles(p: Path):
        im = Image.open(p)
        w, h = im.size
        px = im.load()
        return [[[px[tx * 8 + x, ty * 8 + y] & 15 for x in range(8)] for y in range(8)]
                for ty in range(h // 8) for tx in range(w // 8)]

    prim, sec = (decomp / tilesets[n]["path"] for n in pair.names)
    pals = [pal(prim / f"palettes/{i:02}.pal") for i in range(PALS_IN_PRIMARY)]
    pals += [pal(sec / f"palettes/{i:02}.pal") for i in range(PALS_IN_PRIMARY, 13)]
    gfx = tiles(prim / "tiles.png")
    gfx += [[[0] * 8] * 8] * (TILES_IN_PRIMARY - len(gfx)) + tiles(sec / "tiles.png")

    w, h = lay["width"], lay["height"]
    blocks = load_blocks(decomp / lay["blockdata_filepath"])
    S = 3
    game = Image.new("RGB", (w * 16, h * 16))
    px = game.load()
    for i, b in enumerate(blocks):
        m = pair.metatiles[b & 0x3FF]
        for layer_i in (0, 1):
            for q in range(4):
                e = m[layer_i * 4 + q]
                t, hf, vf, p = e & 0x3FF, e >> 10 & 1, e >> 11 & 1, e >> 12
                if t >= len(gfx) or p >= len(pals):
                    continue
                for y in range(8):
                    for x in range(8):
                        c = gfx[t][7 - y if vf else y][7 - x if hf else x]
                        if layer_i and c == 0:
                            continue
                        px[i % w * 16 + (q & 1) * 8 + x, i // w * 16 + (q >> 1) * 8 + y] = pals[p][c]
    classes = Image.new("RGB", (w * 16, h * 16))
    d = ImageDraw.Draw(classes)
    for i, b in enumerate(blocks):
        for q, c in enumerate(classify(pair, b & 0x3FF, layer, shows, stands, Counter())):
            x0, y0 = i % w * 16 + (q & 1) * 8, i // w * 16 + (q >> 1) * 8
            d.rectangle([x0, y0, x0 + 7, y0 + 7], fill=COLOURS.get(c, (255, 0, 255)))
    blend = Image.blend(game, classes, 0.55)
    out = Image.new("RGB", (w * 16 * S * 2 + 8, h * 16 * S + 24), (30, 30, 30))
    out.paste(game.resize((w * 16 * S, h * 16 * S), Image.NEAREST), (0, 0))
    out.paste(blend.resize((w * 16 * S, h * 16 * S), Image.NEAREST), (w * 16 * S + 8, 0))
    d = ImageDraw.Draw(out)
    x = 4
    for name, col in COLOURS.items():
        d.rectangle([x, h * 16 * S + 6, x + 12, h * 16 * S + 18], fill=col)
        d.text((x + 16, h * 16 * S + 6), name, fill=(255, 255, 255))
        x += 110
    out.save(path)
    print(f"  preview {path}")


if __name__ == "__main__":
    main()
