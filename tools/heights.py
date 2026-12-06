#!/usr/bin/env python3
"""Height maps: seed them, check them against the game, and preview them.

    python tools/heights.py POKEEMERALD_DIR [MAP ...] [--seed] [--preview DIR]

A height map is a text file per map layout, bridge/data/heights/bpee/<Layout>.txt (Route101
for Route101_Layout), kept by hand: this tool writes one only for a layout that has none
(--seed), and never changes one that exists. The bridge embeds them (Emerald.Bridge.HeightMap).

Heights are in tiles: a ledge is 0.5 high, a rock side 1 for each row of rock the game draws
its face with. One token per tile, rows as the map's:

    0  1.5  -0.5     flat, at that height (ground, water, what trees and houses stand on)
    ^  v  <  >       a transition rising north, south, west, east: a ledge, a rock side,
                     stairs or a slope (the game's collision says which can be walked)
    nw ne sw se      an outer corner of a transition: only the diagonal side is high
    NW NE SW SE      an inner corner: both sides next to the diagonal are high

A transition's heights come from the flat tiles on its low and high sides; a run of
transitions shares one rise (a rock side three rows tall rising 1 climbs a third per row).
A run that ends on another transition takes that one's height at its middle (see resolve).
Lines starting with # are comments. A line "deck:" starts a second grid of the same size,
for a surface over the first (a bridge), with . where there is none.

The check (always run, on the maps named or else every map with a file) reports where a file
disagrees with the game: walkable flat neighbours at different heights with no transition
between them (unless the game puts them at different elevations, or one is drawn with an
edge on that side: a sheer drop), a ledge that isn't a transition rising 0.5 away from its
drop, a transition with no flat tile at one of its ends, walkable neighbours the game puts
at different elevations, and connected maps that meet at different heights. Exit status 1
if any.

--seed writes a best-effort map for each named layout without one, solving connected maps
together so they meet at the same height: ledges rise 0.5; where both sides of a ledge are
still connected around it, the ledge's line carries on as a walkable slope to the next
obstacle; water lies at its lowest shore; blocked tiles take the height of the nearest
walkable one, except rock drawn as terraces, which rises a rock side (1) per terrace (see
raise_rock). Check the result in the preview and edit the file.

--preview writes, per map, the game's rendering beside its heights (needs Pillow).
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEIGHTS = ROOT / "bridge/data/heights/bpee"
TILES = ROOT / "bridge/data/tiles_bpee.json"            # the ground classes (gen_tile_classes.py)
RULES = ROOT / "tools/tile_classes/bpee.json"           # their rules, with the rock tops
LEDGE = 0.5
OFF_MAP_RISE = 1.0     # a run going off the map's edge: one rock level (mirrors HeightMap.cs)
ROCK_ROW = 1.0
METATILES_IN_PRIMARY = 512

# rise directions as (dx, dy) towards the high side; corners are two of them
DIRS = {"N": (0, -1), "S": (0, 1), "W": (-1, 0), "E": (1, 0)}
ARROWS = {"^": "N", "v": "S", "<": "W", ">": "E"}
ARROW_OF = {v: k for k, v in ARROWS.items()}
OPPOSITE = {"N": "S", "S": "N", "W": "E", "E": "W"}
CORNERS = {"nw", "ne", "sw", "se"}
HEADER = """\
# {name}: heights in tiles (a ledge is 0.5, a rock side 1). One token per tile:
#   a number: flat, at that height
#   ^ v < >: a transition rising north, south, west, east (ledge, rock side, stairs, slope)
#   nw ne sw se: an outer corner, only the diagonal side high; NW NE SW SE: an inner corner
# Kept by hand; tools/heights.py checks it against the game and previews it.
"""


# -- the format ------------------------------------------------------------------------------

class Cell:
    """A tile of a height map: flat at `height`, or a transition rising towards `rise`
    ("N", "S", "W", "E", or two of them for a corner, outer or not)."""

    __slots__ = ("height", "rise", "inner")

    def __init__(self, height: float | None = None, rise: str | None = None, inner: bool = False):
        self.height, self.rise, self.inner = height, rise, inner

    @property
    def flat(self) -> bool:
        return self.rise is None

    @property
    def corner(self) -> bool:
        return self.rise is not None and len(self.rise) == 2

    def token(self) -> str:
        if self.flat:
            return f"{self.height:g}"
        if self.corner:
            return self.rise.upper() if self.inner else self.rise.lower()
        return ARROW_OF[self.rise]

    @staticmethod
    def parse(tok: str) -> "Cell":
        if tok in ARROWS:
            return Cell(rise=ARROWS[tok])
        if tok.lower() in CORNERS:
            return Cell(rise=tok.upper(), inner=tok.isupper())
        try:
            h = float(tok)
        except ValueError:
            raise ValueError(f"unknown token {tok!r}") from None
        if h * 2 != int(h * 2):
            raise ValueError(f"{tok}: heights go in steps of 0.5")
        return Cell(height=h)


class HeightFile:
    def __init__(self, cells: list[list[Cell]], deck: list[list[float | None]] | None = None):
        self.cells, self.deck = cells, deck
        self.h, self.w = len(cells), len(cells[0]) if cells else 0

    def at(self, x: int, y: int) -> Cell | None:
        return self.cells[y][x] if 0 <= x < self.w and 0 <= y < self.h else None

    @staticmethod
    def read(path: Path) -> "HeightFile":
        grids: list[list[list[str]]] = [[]]
        for n, line in enumerate(path.read_text().splitlines(), 1):
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            if line == "deck:":
                grids.append([])
                continue
            grids[-1].append(line.split())
        rows = grids[0]
        if not rows or any(len(r) != len(rows[0]) for r in rows):
            raise ValueError(f"{path.name}: rows of different lengths")
        cells = []
        for y, r in enumerate(rows):
            try:
                cells.append([Cell.parse(t) for t in r])
            except ValueError as e:
                raise ValueError(f"{path.name} row {y}: {e}") from None
        deck = None
        if len(grids) > 1:
            d = grids[1]
            if len(d) != len(rows) or any(len(r) != len(rows[0]) for r in d):
                raise ValueError(f"{path.name}: the deck isn't the size of the map")
            deck = [[None if t == "." else float(t) for t in r] for r in d]
        return HeightFile(cells, deck)

    def write(self, path: Path, name: str) -> None:
        toks = [[c.token() for c in row] for row in self.cells]
        width = max(len(t) for r in toks for t in r)
        out = HEADER.format(name=name)
        out += "".join(" ".join(t.rjust(width) for t in r).rstrip() + "\n" for r in toks)
        if self.deck:
            out += "deck:\n"
            out += "".join(" ".join(("." if v is None else f"{v:g}").rjust(width) for v in r) + "\n" for r in self.deck)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(out)


def resolve(hf: HeightFile) -> dict[tuple[int, int], tuple[float, float, float, float] | None]:
    """Per transition tile: (low, high, a, b), the run's heights and the part of the rise it
    takes (a..b of 0..1); None where it can't be resolved. Mirrors HeightMap.cs.

    A straight run walks along its rise, through transitions rising the same way, to a flat
    tile each way: those are its heights; where it runs off the map's edge instead, that end
    is one rock level (OFF_MAP_RISE) from the other. A corner takes the run beside it (on either side
    along one of its two ways, rising the other), else the lowest and highest flat tiles
    around it, if they differ. Then, until nothing changes: a run whose end meets another
    transition (a rock face meeting a face that turns, in a mountain) takes that tile's
    height at its middle once it is resolved, and a corner left over takes a run beside it,
    else the lowest and highest of the flat tiles and resolved transitions' middles around
    it."""
    out: dict = {}

    def walk(x, y, d, rise):
        dx, dy = DIRS[d]
        n = 0
        while True:
            x, y = x + dx, y + dy
            c = hf.at(x, y)
            if c is None:
                return n, None, None
            if c.flat:
                return n, c.height, None
            if c.rise != rise:
                return n, None, (x, y)
            n += 1

    def middle(p):
        r = out.get(p)
        return None if r is None else r[0] + (r[1] - r[0]) * (r[2] + r[3]) / 2

    def straight(x, y, late):
        c = hf.cells[y][x]
        up, hi, at_hi = walk(x, y, c.rise, c.rise)
        down, lo, at_lo = walk(x, y, OPPOSITE[c.rise], c.rise)
        if late:
            hi = hi if hi is not None else (middle(at_hi) if at_hi else None)
            lo = lo if lo is not None else (middle(at_lo) if at_lo else None)
        # a run going off the map's edge (no flat beyond it) rises one rock level there
        if hi is None and at_hi is None and lo is not None:
            hi = lo + OFF_MAP_RISE
        elif lo is None and at_lo is None and hi is not None:
            lo = hi - OFF_MAP_RISE
        n = up + down + 1
        return None if hi is None or lo is None else (lo, hi, down / n, (down + 1) / n)

    def corner(x, y, late):
        c = hf.cells[y][x]
        r = None
        for d in (c.rise[0], c.rise[1]):
            # the run beside the corner, on either side along d, rises the pair's other way
            other = c.rise[1] if d == c.rise[0] else c.rise[0]
            for side in (d, OPPOSITE[d]):
                nx, ny = x + DIRS[side][0], y + DIRS[side][1]
                if out.get((nx, ny)) and hf.at(nx, ny).rise == other:
                    r = r or out[(nx, ny)]
        if r is None:
            # the lowest and highest flat tiles around it (later, the middles of the
            # transitions around it too)
            hs = []
            for j in (-1, 0, 1):
                for i in (-1, 0, 1):
                    n = hf.at(x + i, y + j)
                    if n is None or (i, j) == (0, 0):
                        continue
                    if n.flat:
                        hs.append(n.height)
                    elif late and middle((x + i, y + j)) is not None:
                        hs.append(middle((x + i, y + j)))
            r = (min(hs), max(hs), 0.0, 1.0) if hs and max(hs) > min(hs) else None
        return r

    cells = [(x, y) for y in range(hf.h) for x in range(hf.w) if not hf.cells[y][x].flat]
    for x, y in cells:
        if not hf.cells[y][x].corner:
            out[(x, y)] = straight(x, y, False)
    for x, y in cells:
        if hf.cells[y][x].corner:
            out[(x, y)] = corner(x, y, False)
    changed = True
    while changed:
        changed = False
        for x, y in cells:
            if out[(x, y)] is None:
                r = corner(x, y, True) if hf.cells[y][x].corner else straight(x, y, True)
                if r is not None:
                    out[(x, y)] = r
                    changed = True
    return out


# -- the game's maps --------------------------------------------------------------------------

def snake(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


class Game:
    def __init__(self, decomp: Path):
        self.decomp = decomp
        data = json.loads((ROOT / "bridge/data/bpee.json").read_text())
        self.mb = {v: k for k, v in data["metatile_behaviors"].items()}
        self.surfable = set(data["surfable_behaviors"])
        self.layouts = {l["id"]: l for l in json.loads((decomp / "data/layouts/layouts.json").read_text())["layouts"]
                        if "name" in l}
        self.by_name = {l["name"].removesuffix("_Layout"): l for l in self.layouts.values()}
        self.maps = {}
        for p in sorted((decomp / "data/maps").glob("*/map.json")):
            m = json.loads(p.read_text())
            self.maps[m["id"]] = m
        self._attrs = {}
        tiles = json.loads(TILES.read_text())
        self.object_labels = tiles["objects"]["labels"]
        self.object_rows = tiles["objects"]["tilesets"]
        letters = tiles["ground"]["classes"]
        self.ground = {ts: [[letters[c] for c in row] for row in rows]
                       for ts, rows in tiles["ground"]["tilesets"].items()}
        self.rules = json.loads(RULES.read_text())
        self._tops = {}

    def rock_tops(self, primary: str, secondary: str) -> set[int]:
        """The metatiles of the pair that are a rock side's level top: every quadrant of their
        bottom layer one of the rules' heights.rock_top tiles, nothing in the top layer."""
        key = (primary, secondary)
        if key not in self._tops:
            import gen_tile_classes as gtc
            sets = {k: v for k, v in self.rules["tilesets"].items()}
            for ts in key:
                sets.setdefault(ts, {"path": self.tileset_dir(ts)} | ({"primary": primary} if ts == secondary else {}))
            rule = self.rules.get("heights", {}).get("rock_top", {})
            table = gtc.tile_table(self.rules, {ts: {"top": specs} for ts, specs in rule.items()}, sets)
            pair = gtc.Pair(self.decomp, sets, primary, secondary)

            def top(e):
                t, p = e & 0x3FF, e >> 12
                return (pair.owner(t), t, p) in table or (pair.owner(t), t, None) in table
            self._tops[key] = {mt for mt, m in enumerate(pair.metatiles)
                               if all(top(e) for e in m[:4]) and not any(e & 0x3FF for e in m[4:])}
        return self._tops[key]

    def rock_lips(self, primary: str, secondary: str) -> set[int]:
        """The metatiles of the pair drawn with a rock lip along their north edge (a top whose
        ground drops to the north, out of the game's sight): every quadrant of their top
        layer one of the rules' heights.rock_lip tiles."""
        key = ("lip", primary, secondary)
        if key not in self._tops:
            import gen_tile_classes as gtc
            sets = {k: v for k, v in self.rules["tilesets"].items()}
            for ts in (primary, secondary):
                sets.setdefault(ts, {"path": self.tileset_dir(ts)} | ({"primary": primary} if ts == secondary else {}))
            rule = self.rules.get("heights", {}).get("rock_lip", {})
            table = gtc.tile_table(self.rules, {ts: {"lip": specs} for ts, specs in rule.items()}, sets)
            pair = gtc.Pair(self.decomp, sets, primary, secondary)

            def lip(e):
                t, p = e & 0x3FF, e >> 12
                return (pair.owner(t), t, p) in table or (pair.owner(t), t, None) in table
            self._tops[key] = {mt for mt, m in enumerate(pair.metatiles) if all(lip(e) for e in m[4:])}
        return self._tops[key]

    def tileset_dir(self, name: str) -> str:
        base = snake(name.removeprefix("gTileset_"))
        for kind in ("primary", "secondary"):
            if (self.decomp / "data/tilesets" / kind / base).is_dir():
                return f"data/tilesets/{kind}/{base}"
        raise SystemExit(f"no folder for {name}")

    def attributes(self, primary: str, secondary: str) -> list[int]:
        key = (primary, secondary)
        if key not in self._attrs:
            a = []
            for i, ts in enumerate(key):
                raw = (self.decomp / self.tileset_dir(ts) / "metatile_attributes.bin").read_bytes()
                vals = list(struct.unpack(f"<{len(raw) // 2}H", raw))
                if i == 0:
                    vals += [0] * (METATILES_IN_PRIMARY - len(vals))
                a += vals
            self._attrs[key] = a
        return self._attrs[key]

    def layout(self, name: str) -> "Layout":
        return Layout(self, self.by_name[name])

    def layouts_of_maps(self) -> dict[str, list[dict]]:
        """Layout name -> the maps using it."""
        out: dict[str, list[dict]] = {}
        for m in self.maps.values():
            if m["layout"] in self.layouts:
                out.setdefault(self.layouts[m["layout"]]["name"].removesuffix("_Layout"), []).append(m)
        return out

    def connections(self, name: str) -> list[tuple[str, int, str]]:
        """(direction, offset, layout name) of each map connection of the layout's maps."""
        out = []
        for m in self.layouts_of_maps().get(name, []):
            for c in m.get("connections") or []:
                other = self.maps.get(c["map"])
                if other and other["layout"] in self.layouts and c["direction"] in ("up", "down", "left", "right"):
                    out.append((c["direction"], c["offset"], self.layouts[other["layout"]]["name"].removesuffix("_Layout")))
        return out


class Layout:
    def __init__(self, game: Game, lay: dict):
        self.game, self.lay = game, lay
        self.name = lay["name"].removesuffix("_Layout")
        self.w, self.h = lay["width"], lay["height"]
        raw = (game.decomp / lay["blockdata_filepath"]).read_bytes()
        self.blocks = list(struct.unpack(f"<{self.w * self.h}H", raw[: self.w * self.h * 2]))
        attrs = game.attributes(lay["primary_tileset"], lay["secondary_tileset"])
        self.behavior = [game.mb.get(attrs[b & 0x3FF] & 0xFF, "") if (b & 0x3FF) < len(attrs) else ""
                         for b in self.blocks]
        self.behavior_id = [attrs[b & 0x3FF] & 0xFF if (b & 0x3FF) < len(attrs) else 0 for b in self.blocks]
        self.primary, self.secondary = lay["primary_tileset"], lay["secondary_tileset"]

    def ground(self, x, y) -> list[str] | None:
        """The ground classes of the tile's four quadrants (tiles_bpee.json), None where its
        tileset has none."""
        mt = self.blocks[y * self.w + x] & 0x3FF
        ts, i = (self.primary, mt) if mt < METATILES_IN_PRIMARY else (self.secondary, mt - METATILES_IN_PRIMARY)
        rows = self.game.ground.get(ts)
        return list(rows[i]) if rows and i < len(rows) else None

    def objects(self, x, y) -> set[str]:
        """The object kinds drawn on the tile, either layer (tiles_bpee.json)."""
        mt = self.blocks[y * self.w + x] & 0x3FF
        ts, i = (self.primary, mt) if mt < METATILES_IN_PRIMARY else (self.secondary, mt - METATILES_IN_PRIMARY)
        rows = self.game.object_rows.get(ts)
        row = rows[i] if rows and i < len(rows) else ""
        return {self.game.object_labels[c].split(":")[0] for c in row if c != "."}

    def rocky(self, x, y) -> bool:
        """A tile drawn as rock (most of its quadrants), blocked or not."""
        g = self.ground(x, y)
        return bool(g and g.count("rock") >= 2 and not self.water(x, y))

    def rock(self, x, y) -> bool:
        """A blocked tile drawn as rock: part of a rock side."""
        return bool(self.collision(x, y)) and self.rocky(x, y)

    def _hint(self, x, y, section: str):
        """The rules' heights.<section> entry for this tile's metatile: per tileset, either a
        list of metatiles (True if listed) or {value: [metatiles]} (the value it is under)."""
        mt = self.blocks[y * self.w + x] & 0x3FF
        ts = self.primary if mt < METATILES_IN_PRIMARY else self.secondary
        rule = self.game.rules.get("heights", {}).get(section, {}).get(ts)
        if isinstance(rule, list):
            return any(int(m, 16) == mt for m in rule)
        for value, mts in (rule or {}).items():
            if not value.startswith("_") and any(int(m, 16) == mt for m in mts):
                return value
        return None

    def rock_face(self, x, y) -> str | None:
        """Which way a rock face rises, from the rules' heights.rock_face, if they say."""
        return self._hint(x, y, "rock_face")

    def rock_top(self, x, y) -> bool:
        """A tile drawn as a rock side's level top (blocked, or a plateau walked on): drawn only
        with the rules' heights.rock_top tiles, or one of their heights.rock_top_metatiles."""
        return self.rocky(x, y) and (self.blocks[y * self.w + x] & 0x3FF in self.game.rock_tops(self.primary, self.secondary)
                                    or bool(self._hint(x, y, "rock_top_metatiles")))

    def rock_lip(self, x, y) -> bool:
        """A top drawn with a rock lip along its north edge: the ground north of it is lower.
        The lip is in the top layer (heights.rock_lip tiles), or the rules' heights.rock_lip_metatiles
        name the metatile (a lip drawn in the bottom layer)."""
        return (self.blocks[y * self.w + x] & 0x3FF in self.game.rock_lips(self.primary, self.secondary)
                or bool(self._hint(x, y, "rock_lip_metatiles")))

    def lip_edges(self, x, y) -> str:
        """Which edges of a lip drop: "N", or the directions the rules' heights.lip_edges give
        its metatile ("NE": north and east, a corner)."""
        return self._hint(x, y, "lip_edges") or "N"

    def inside(self, x, y):
        return 0 <= x < self.w and 0 <= y < self.h

    def collision(self, x, y):
        return self.blocks[y * self.w + x] >> 10 & 3

    def elevation(self, x, y):
        return self.blocks[y * self.w + x] >> 12

    def edge(self, x, y) -> str | None:
        """The way a walkable tile drawn with an edge along one side rises (the rules'
        heights.edge): "S" for General's 0x002, grass with a rock rim along its north. The
        tile is level ground; past that side the ground drops away, sheer."""
        return self._hint(x, y, "edge")

    def parted(self, x, y, nx, ny) -> bool:
        """Neighbours with a sheer drop between them: the game's elevations keep them apart,
        or one is drawn with an edge on the side facing the other."""
        if self.apart(x, y, nx, ny):
            return True
        for (ax, ay), (bx, by) in (((x, y), (nx, ny)), ((nx, ny), (x, y))):
            r = self.edge(ax, ay)
            if r and (bx - ax, by - ay) == tuple(-v for v in DIRS[r]):
                return True
        return False

    def apart(self, x, y, nx, ny) -> bool:
        """Neighbours the game's elevations keep apart: both on a layer (2 to 14), not the same."""
        a, b = self.elevation(x, y), self.elevation(nx, ny)
        return a != b and 1 < a < 15 and 1 < b < 15

    def beh(self, x, y):
        return self.behavior[y * self.w + x]

    def water(self, x, y):
        return self.behavior_id[y * self.w + x] in self.game.surfable

    def walkable(self, x, y):
        """Can be stood on (on foot or surfing); ledges can only be jumped over."""
        return self.collision(x, y) == 0 and "JUMP" not in self.beh(x, y)

    def tree(self, x, y):
        return "TREE" in self.beh(x, y)

    # ledges, as bridge/Ledges.cs reads them
    def ledges(self) -> dict[tuple[int, int], tuple[str, str]]:
        """(x, y) -> (kind, rise): kind "straight" (rise one of N S W E), "outer" or "inner"
        (rise a corner, NW...)."""
        jump = {"MB_JUMP_SOUTH": "S", "MB_JUMP_NORTH": "N", "MB_JUMP_EAST": "E", "MB_JUMP_WEST": "W"}
        # an outside corner: the high ground's corner it is (MB_JUMP_SOUTHEAST is its south-east)
        outer = {"MB_JUMP_SOUTHEAST": "NW", "MB_JUMP_SOUTHWEST": "NE", "MB_JUMP_NORTHEAST": "SW", "MB_JUMP_NORTHWEST": "SE"}
        pieces = {}
        for y in range(self.h):
            for x in range(self.w):
                b = self.beh(x, y)
                drawn = self._hint(x, y, "ledge")          # blocked, drawn as a ledge
                if b in jump:
                    pieces[(x, y)] = ("straight", OPPOSITE[jump[b]])
                elif b in outer:
                    pieces[(x, y)] = ("outer", outer[b])
                elif drawn:
                    pieces[(x, y)] = ("straight", drawn) if len(drawn) == 1 else \
                        ("outer" if drawn.islower() else "inner", drawn.upper())
        # inside corners are plain blocked tiles where two runs meet at a right angle, the low
        # ground between them: a run beside it on one axis and one on the other, both rising
        # away from the corner's low side
        for y in range(self.h):
            for x in range(self.w):
                if (x, y) in pieces or self.collision(x, y) == 0 or self.tree(x, y):
                    continue
                vert = horiz = None
                for d, (dx, dy) in DIRS.items():
                    p = pieces.get((x + dx, y + dy))
                    if not p or p[0] != "straight":
                        continue
                    if d in "WE" and p[1] in "NS":
                        vert = (d, p[1])    # a run along x carries on into this tile
                    if d in "NS" and p[1] in "WE":
                        horiz = (d, p[1])
                if vert and horiz:
                    (dv, rv), (dh, rh) = vert, horiz
                    # the low ground lies opposite both rises; inner if the runs come from it
                    if dv == OPPOSITE[rh] and dh == OPPOSITE[rv]:
                        pieces[(x, y)] = ("inner", rv + rh)
                # a run meeting an outer corner, turning: also an inside corner
                if (x, y) not in pieces:
                    for d, (dx, dy) in DIRS.items():
                        p = pieces.get((x + dx, y + dy))
                        if p and p[0] == "outer":
                            for d2, (ex, ey) in DIRS.items():
                                q = pieces.get((x + ex, y + ey))
                                if q and q[0] == "straight" and d2 in ("WE" if d in "NS" else "NS") \
                                        and q[1] in p[1] and d2 == OPPOSITE[next(c for c in p[1] if c != q[1])]:
                                    pieces[(x, y)] = ("inner", p[1])
        return pieces


# -- seeding ------------------------------------------------------------------------------------

def components(lay: Layout, barrier: set) -> tuple[list[list[int]], list[set]]:
    """Connected walkable areas (land and water apart), split by the barrier tiles and at
    sheer drops: where the game's elevations keep neighbours apart, or along the drawn edge
    of a tile with one (heights.edge)."""
    comp = [[-1] * lay.w for _ in range(lay.h)]
    members = []
    for y in range(lay.h):
        for x in range(lay.w):
            if comp[y][x] >= 0 or (x, y) in barrier or not lay.walkable(x, y):
                continue
            wet = lay.water(x, y)
            k = len(members)
            members.append(set())
            q = deque([(x, y)])
            comp[y][x] = k
            while q:
                cx, cy = q.popleft()
                members[k].add((cx, cy))
                for dx, dy in DIRS.values():
                    nx, ny = cx + dx, cy + dy
                    if lay.inside(nx, ny) and comp[ny][nx] < 0 and (nx, ny) not in barrier \
                            and lay.walkable(nx, ny) and lay.water(nx, ny) == wet \
                            and not lay.parted(cx, cy, nx, ny):
                        comp[ny][nx] = k
                        q.append((nx, ny))
    return comp, members


def seed(lay: Layout, fixed: dict[tuple[int, int], float],
         given: dict[tuple[int, int], tuple[str, str, float]] | None = None) -> tuple[HeightFile, list[str]]:
    """A best-effort height map for a layout; `fixed` holds heights along its seams with maps
    already done. `given` adds transitions the game's behaviors don't show (rock sides,
    stairs): (x, y) -> (kind, rise, how much it rises), kind "straight", "outer" or "inner"
    as for ledges; the heights around them are solved with them."""
    notes = []
    pieces = lay.ledges()
    trans: dict[tuple[int, int], tuple[str, str]] = dict(pieces)
    straight = {p: r for p, (k, r) in pieces.items() if k == "straight"}
    steps: dict[tuple[int, int], tuple[str, float]] = {}
    given = dict(given or {})
    # stairs down a cliff between ground that isn't rock (Route 115's from its beach to the
    # grass above; the mountain's, between rock tops, are raise_rock's): a run of walkable
    # tiles with rock faces at either end, ground north and south, rises a rock level the way
    # the faces do (north unless the rules make them rise south)
    def face_rise(x, y):
        if (x, y) in pieces:
            return None
        r = lay.rock_face(x, y) or "N"
        return "N" if "n" in r.lower() else "S" if "s" in r.lower() else None

    def stair(x, y):
        return ((x, y) not in pieces and (x, y) not in given and 0 < y < lay.h - 1
                and lay.walkable(x, y) and not lay.water(x, y) and not lay.rocky(x, y)
                and all(lay.walkable(x, j) and not lay.water(x, j) and not lay.rocky(x, j) for j in (y - 1, y + 1)))
    for y in range(1, lay.h - 1):
        x = 1
        while x < lay.w - 1:
            end = x
            while end < lay.w - 1 and stair(end, y):
                end += 1
            if end > x and lay.rock(x - 1, y) and lay.rock(end, y) \
                    and face_rise(x - 1, y) and face_rise(x - 1, y) == face_rise(end, y):
                for sx in range(x, end):
                    given[(sx, y)] = ("straight", face_rise(x - 1, y), ROCK_ROW)
            x = end + 1
    for p, (k, r, amount) in given.items():
        trans[p] = (k, r)
        straight.pop(p, None)
        if k == "straight":
            steps[p] = (r, amount)

    # ledges whose two sides are still joined around them carry on as walkable slopes
    for _ in range(8):
        comp, _m = components(lay, set(trans))
        grew = False
        for (x, y), rise in list(straight.items()):
            hx, hy = x + DIRS[rise][0], y + DIRS[rise][1]
            lx, ly = x - DIRS[rise][0], y - DIRS[rise][1]
            if not (lay.inside(hx, hy) and lay.inside(lx, ly)) or comp[hy][hx] < 0 or comp[hy][hx] != comp[ly][lx]:
                continue
            for side in ("WE" if rise in "NS" else "NS"):
                dx, dy = DIRS[side]
                if (x + dx, y + dy) in trans:
                    continue                      # the line carries on as a ledge
                # through walkable tiles (they become the slope) and past obstacles (a tree
                # in the line), to the map's edge, water, rock (a cliff) or another transition
                cx, cy = x + dx, y + dy
                while (lay.inside(cx, cy) and not lay.water(cx, cy) and (cx, cy) not in trans
                       and not lay.rock(cx, cy) and not lay.parted(cx - dx, cy - dy, cx, cy)):
                    fx, fy, bx, by = cx - DIRS[rise][0], cy - DIRS[rise][1], cx + DIRS[rise][0], cy + DIRS[rise][1]
                    if lay.walkable(cx, cy) and all(lay.inside(i, j) and lay.walkable(i, j) and not lay.water(i, j)
                                                    for i, j in ((fx, fy), (bx, by))):
                        # ground in front and behind: a slope between them
                        trans[(cx, cy)] = ("slope", rise)
                        straight[(cx, cy)] = rise
                        grew = True
                    cx, cy = cx + dx, cy + dy
        if not grew:
            break

    comp, members = components(lay, set(trans))
    # each ledge or slope: the comp behind it is LEDGE above the one in front (a given
    # transition: its own rise)
    edges = []
    for (x, y), (rise, amount) in [(p, (r, LEDGE)) for p, r in straight.items()] + list(steps.items()):
        hx, hy = x + DIRS[rise][0], y + DIRS[rise][1]
        lx, ly = x - DIRS[rise][0], y - DIRS[rise][1]
        if lay.inside(hx, hy) and lay.inside(lx, ly) and comp[hy][hx] >= 0 and comp[ly][lx] >= 0:
            edges.append((comp[hy][hx], comp[ly][lx], (x, y), amount, 0 if amount == ROCK_ROW else 2))
    # a mountain: rock joined to a terrace's top (not a boulder); the areas at its foot
    # (below) have its terraces whole levels above them
    def mountain_rock(x, y):
        return (x, y) not in trans and (lay.rock_top(x, y) or (
            lay.rock(x, y) and not lay.objects(x, y) & {"boulder", "big_boulder"}))
    mountain: set[tuple[int, int]] = set()
    q = deque((x, y) for y in range(lay.h) for x in range(lay.w) if lay.rock_top(x, y) and mountain_rock(x, y))
    mountain.update(q)
    while q:
        x, y = q.popleft()
        for dx, dy in DIRS.values():
            n = (x + dx, y + dy)
            if lay.inside(*n) and n not in mountain and mountain_rock(*n):
                mountain.add(n)
                q.append(n)
    cliffs: set[tuple[int, int]] = set()
    # a cliff one tile wide the rules give a rise (Route 115's coast, 0x088 rising east from
    # its beach) between ground that isn't rock: the high side a rock level above the low
    for y in range(lay.h):
        for x in range(lay.w):
            rise = lay.rock_face(x, y) if lay.rock(x, y) and (x, y) not in trans else None
            # (a face of such a cliff, its corners too: the ground around it isn't rock)
            if rise and all(lay.rock(x + dx, y + dy) or not lay.rocky(x + dx, y + dy)
                            for dx, dy in DIRS.values() if lay.inside(x + dx, y + dy)):
                cliffs.add((x, y))
            if rise not in ("N", "S", "E", "W"):
                continue
            hx, hy = x + DIRS[rise][0], y + DIRS[rise][1]
            lx, ly = x - DIRS[rise][0], y - DIRS[rise][1]
            if (lay.inside(hx, hy) and lay.inside(lx, ly) and comp[hy][hx] >= 0 and comp[ly][lx] >= 0
                    and comp[hy][hx] != comp[ly][lx] and not lay.rocky(hx, hy) and not lay.rocky(lx, ly)):
                edges.append((comp[hy][hx], comp[ly][lx], (x, y), ROCK_ROW, 0))
    # ground at the water's edge (no cliff between) lies at the water's height, once the
    # water has one (water takes its lowest shore, below, not just any)
    for y in range(lay.h):
        for x in range(lay.w):
            for dx, dy in ((1, 0), (0, 1)):
                nx, ny = x + dx, y + dy
                if not lay.inside(nx, ny) or comp[y][x] < 0 or comp[ny][nx] < 0 or comp[y][x] == comp[ny][nx]:
                    continue
                if lay.water(x, y) != lay.water(nx, ny):
                    wet, dry = ((x, y), (nx, ny)) if lay.water(x, y) else ((nx, ny), (x, y))
                    edges.append((comp[dry[1]][dry[0]], comp[wet[1]][wet[0]], dry, 0.0, 1))
    # water on all sides of rocks standing in it is one water (boulders on a diagonal part
    # Route 115's bay from the open sea, though no tile of one touches the other)
    def boulder(x, y):
        return lay.inside(x, y) and lay.objects(x, y) & {"boulder", "big_boulder"}
    seen: set[tuple[int, int]] = set()
    for y in range(lay.h):
        for x in range(lay.w):
            if (x, y) in seen or not boulder(x, y):
                continue
            group, q, wet = {(x, y)}, deque([(x, y)]), set()
            while q:
                bx, by = q.popleft()
                for dx in (-1, 0, 1):
                    for dy in (-1, 0, 1):
                        n = (bx + dx, by + dy)
                        if n in group or not lay.inside(*n):
                            continue
                        if boulder(*n):
                            group.add(n)
                            q.append(n)
                        elif lay.water(*n) and comp[n[1]][n[0]] >= 0:
                            wet.add((comp[n[1]][n[0]], n))
            seen |= group
            ks = sorted({k for k, _ in wet})
            for k in ks[1:]:
                edges.append((ks[0], k, next(n for c, n in wet if c == k), 0.0, 0))
    land = [k for k in range(len(members)) if not lay.water(*next(iter(members[k])))]

    seeds: dict[tuple[int, int], float] = {}

    def solve(edges):
        """Each area's height from the seams and the edges; with the conflicting edges."""
        height: dict[int, float] = {}
        for (x, y), h in list(fixed.items()) + list(seeds.items()):
            if lay.inside(x, y) and comp[y][x] >= 0 and comp[y][x] not in height:
                height[comp[y][x]] = h
        if not height and land:
            height[max(land, key=lambda k: len(members[k]))] = 0.0
        # surest first: rock sides and stairs, then shores, then ledges, so that where the
        # map's drawing disagrees with itself a ledge gives way rather than water standing
        # above its beach
        ranked = sorted(edges, key=lambda e: e[4])

        def propagate():
            while True:
                for hi, lo, at, amount, rank in ranked:
                    if hi in height and lo not in height and rank != 1:
                        height[lo] = height[hi] - amount
                        break
                    if lo in height and hi not in height:
                        height[hi] = height[lo] + amount
                        break
                else:
                    break
        propagate()
        # water lies at its lowest shore; areas reached only over water take its height
        for _ in range(len(members)):
            grew = False
            for k, mem in enumerate(members):
                wet = lay.water(*next(iter(mem)))
                if k in height:
                    continue
                shores = {height[comp[y + dy][x + dx]] for (x, y) in mem for dx, dy in DIRS.values()
                          if lay.inside(x + dx, y + dy) and comp[y + dy][x + dx] in height
                          and lay.water(x + dx, y + dy) != wet}
                if shores:
                    height[k] = min(shores)
                    grew = True
            propagate()
            if not grew:
                break
        conflicts = [(hi, lo, at, amount) for hi, lo, at, amount, rank in ranked
                     if hi in height and lo in height and height[hi] != height[lo] + amount
                     and not (rank == 1 and height[lo] < height[hi])]
        return height, conflicts

    foot = {comp[y][x] for y in range(lay.h) for x in range(lay.w)
            if comp[y][x] >= 0 and any((x + dx, y + dy) in mountain for dx, dy in DIRS.values())}
    # a ledge line that would leave such an area half a level off is local: the area keeps
    # the height in front of it and the ground right behind the ledge is a mound (below).
    # One line at a time, the one that leaves the fewest feet off, then the fewest tiles.
    lines: dict[tuple[int, int], set] = {}
    for hi, lo, at, amount, rank in edges:
        if rank == 2 and at in straight:
            lines.setdefault((min(hi, lo), max(hi, lo)), set()).add(at)
    local: set[tuple[int, int]] = set()

    def attempt(local):
        height, conflicts = solve([(hi, lo, at, 0.0, 3) if at in local else (hi, lo, at, amount, rank)
                                   for hi, lo, at, amount, rank in edges])
        return height, conflicts, {k for k in foot if k in height and height[k] % 1}

    # how far the areas miss a seam: ledges between two seams that disagree (Route 115's
    # three down to Rustboro, whose sea is a rock level below the town) are local too
    def missed(height, conflicts):
        return sum(abs(height[hi] - height[lo] - amount) for hi, lo, at, amount in conflicts
                   if {hi, lo} & seamed)
    seamed = {comp[y][x] for (x, y) in fixed if lay.inside(x, y) and comp[y][x] >= 0}
    height, conflicts, half = attempt(local)
    while half or missed(height, conflicts):
        best = None
        for (a, b), tiles in lines.items():
            if tiles <= local or not ({a, b} & half or missed(height, conflicts)):
                continue
            h, c, f = attempt(local | tiles)
            key = (missed(h, c), len(f), len(tiles))
            if key < (missed(height, conflicts), len(half), 0) and (best is None or key < best[0]):
                best = (key, tiles, h, c, f)
        if best is None:
            break
        local |= best[1]
        height, conflicts, half = best[2], best[3], best[4]
    # an area reached from nowhere (a strip of grass between a railing and a sea cliff) takes
    # the height of the nearest area across what blocks it (not across water, a cliff or a
    # transition), and its edges carry that on (the sea a rock level below the cliff)
    while True:
        todo = {k for k in land if k not in height and len(members[k]) > 4}
        near: dict[tuple[int, int], float] = {}
        q = deque()
        for y in range(lay.h):
            for x in range(lay.w):
                if comp[y][x] in height and not lay.water(x, y):
                    near[(x, y)] = height[comp[y][x]]
                    q.append((x, y))
        found = {}
        while q and todo and not found:
            x, y = q.popleft()
            for dx, dy in DIRS.values():
                n = (x + dx, y + dy)
                if (not lay.inside(*n) or n in near or n in trans or n in cliffs
                        or lay.water(*n)):
                    continue
                k = comp[n[1]][n[0]]
                if k in todo:
                    # one at a time, nearest first: what its edges settle (the sea below a
                    # cliff) can then reach the rest (a beach on that sea) before they guess
                    if not found:
                        found[k] = n
                        seeds[n] = near[(x, y)]
                elif k < 0:
                    near[n] = near[(x, y)]
                    q.append(n)
        if not found:
            break
        height, conflicts, half = attempt(local)
    for hi, lo, at, amount in conflicts:
        notes.append(f"{lay.name} {at}: a step of {amount:g} between areas at {height[hi]:g} and {height[lo]:g}")
    # areas reached from nowhere (a pocket between trees) are left to the fill below, which
    # gives them the height of the ground around them
    for k in range(len(members)):
        if k not in height and len(members[k]) > 4:
            notes.append(f"{lay.name}: an area at {sorted(members[k])[0]} is reached from nowhere")

    # every tile: walkable ones their area's height, transitions their token, the rest the
    # height of the nearest walkable tile
    cells: list[list[Cell | None]] = [[None] * lay.w for _ in range(lay.h)]
    q = deque()
    for y in range(lay.h):
        for x in range(lay.w):
            if (x, y) in trans:
                kind, rise = trans[(x, y)]
                cells[y][x] = Cell(rise=rise, inner=kind == "inner")
            elif comp[y][x] in height:
                cells[y][x] = Cell(height=height[comp[y][x]])
                q.append((x, y))
    # (first not past those cliffs, so what stands behind one, trees on top of it, takes the
    # height of the ground up there and not of the ground at its foot)
    for through_rock in (False, True):
        if through_rock:
            q = deque((x, y) for y in range(lay.h) for x in range(lay.w)
                      if cells[y][x] is not None and cells[y][x].flat)
        while q:
            x, y = q.popleft()
            if not through_rock and (x, y) in cliffs:
                continue
            for dx, dy in DIRS.values():
                nx, ny = x + dx, y + dy
                if lay.inside(nx, ny) and cells[ny][nx] is None:
                    cells[ny][nx] = Cell(height=cells[y][x].height)
                    q.append((nx, ny))
    for row in cells:
        for x, c in enumerate(row):
            if c is None:
                row[x] = Cell(height=0.0)
    # a ledge local, or that can't rise the way it is drawn (the drawing disagrees with
    # itself): the ground right behind it is a mound LEDGE above the ground in front, sloping
    # to its area around it; where that ground is another ledge's, the ground in front is a
    # dip LEDGE below the ground behind instead; where both are, the ledge is flat (the check
    # names it). A slope carrying a ledge on turns round where its areas came out the other
    # way, or is flat between areas of one height.
    def area_at(x, y):
        return height.get(comp[y][x]) if lay.inside(x, y) and comp[y][x] >= 0 else None
    # the ground in front of and behind each straight transition: which ones it serves
    serves: dict[tuple[int, int], set] = {}
    for p, r in list(straight.items()) + [(p, r) for p, (r, _a) in steps.items()]:
        for sgn in (1, -1):
            serves.setdefault((p[0] + sgn * DIRS[r][0], p[1] + sgn * DIRS[r][1]), set()).add(p)
    bad: dict[tuple[int, int], list] = {}
    for (x, y), rise in straight.items():
        hx, hy = x + DIRS[rise][0], y + DIRS[rise][1]
        lx, ly = x - DIRS[rise][0], y - DIRS[rise][1]
        if not (lay.inside(hx, hy) and lay.inside(lx, ly)):
            continue
        hi, lo = area_at(hx, hy), area_at(lx, ly)
        if lo is None and hi is None:
            continue
        if trans[(x, y)][0] == "slope":
            if hi is not None and lo is not None and hi != lo + LEDGE:
                cells[y][x] = Cell(rise=OPPOSITE[rise]) if hi < lo else Cell(rise=rise) if hi > lo else Cell(height=hi)
            continue
        if hi is not None and lo is not None and hi == lo + LEDGE:
            continue
        bad.setdefault((comp[hy][hx], comp[ly][lx]), []).append(((x, y), rise, hi, lo))
    band: dict[tuple[int, int], float] = {}
    for tiles in bad.values():
        own = {p for p, *_ in tiles}

        def fits(side):
            for (x, y), rise, hi, lo in tiles:
                sx, sy = (x + side * DIRS[rise][0], y + side * DIRS[rise][1])
                if (sx, sy) in trans or (side == 1 and lo is None) or (side == -1 and hi is None):
                    return False
                if serves.get((sx, sy), set()) - own:
                    return False
            return True
        side = 1 if fits(1) else -1 if fits(-1) else 0
        for (x, y), rise, hi, lo in tiles:
            if side:
                p = (x + side * DIRS[rise][0], y + side * DIRS[rise][1])
                band[p] = lo + LEDGE if side == 1 else hi - LEDGE
            else:
                cells[y][x] = Cell(height=max(h for h in (hi, lo) if h is not None))
    for (x, y), h in band.items():
        cells[y][x] = Cell(height=h)
    DIAG = {"NE": (1, -1), "NW": (-1, -1), "SE": (1, 1), "SW": (-1, 1)}
    around = {(x + dx, y + dy) for (x, y) in band if lay.walkable(x, y) for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    for (x, y) in around:
        if not lay.inside(x, y) or (x, y) in band or (x, y) in trans or comp[y][x] < 0 or not lay.walkable(x, y):
            continue
        area = height.get(comp[y][x])
        if area is None:
            continue
        sides = [d for d, (dx, dy) in DIRS.items() if band.get((x + dx, y + dy), area) != area]
        diag = [d for d, (dx, dy) in DIAG.items() if band.get((x + dx, y + dy), area) != area]
        if not (sides or diag):
            continue
        up = max(band[n] for n in ((x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)) if n in band) > area

        def corner(dirs):
            return "".join(d for d in "NS" if d in dirs) + "".join(d for d in "EW" if d in dirs)
        if len(sides) == 1:
            cells[y][x] = Cell(rise=sides[0] if up else OPPOSITE[sides[0]])
        elif len(sides) == 2 and sides[0] != OPPOSITE[sides[1]]:
            # between the mound's two sides: high on both (inner), or a dip's low corner
            cells[y][x] = Cell(rise=corner(sides), inner=True) if up else \
                Cell(rise=corner([OPPOSITE[d] for d in sides]))
        elif not sides and len(diag) == 1:
            # off the mound's corner: only the diagonal high (outer), or a dip's
            cells[y][x] = Cell(rise=diag[0]) if up else \
                Cell(rise=corner([OPPOSITE[c] for c in diag[0]]), inner=True)
        else:
            cells[y][x] = Cell(height=max(band.get((x + dx, y + dy), area) for dx, dy in DIRS.values()))
    # slopes (a ledge's carried on, a mound's) that end up rising nowhere are flat, at the
    # height of the higher ground beside them
    soft = {p for p, (k, _r) in trans.items() if k == "slope"} | (around - set(band) - set(trans))
    for _ in range(4):
        res = resolve(HeightFile([[c if c is not None else Cell(height=0.0) for c in row] for row in cells]))
        flat = [(x, y) for (x, y) in soft if lay.inside(x, y) and cells[y][x] is not None and not cells[y][x].flat
                and (res.get((x, y)) is None or res[(x, y)][1] <= res[(x, y)][0])]
        if not flat:
            break
        for x, y in flat:
            hs = [cells[y + dy][x + dx].height for dx, dy in DIRS.values()
                  if lay.inside(x + dx, y + dy) and cells[y + dy][x + dx] is not None and cells[y + dy][x + dx].flat]
            cells[y][x] = Cell(height=max(hs) if hs else 0.0)
    hf = HeightFile(cells)
    raise_rock(lay, hf, notes)
    # a cliff the rules give a rise that is still flat (on a map without terraces, or one
    # drawn as a boulder: Rustboro's coast, 0x17A, rising from the sea) rises where the ground
    # behind it is higher than the ground in front
    for (x, y) in sorted(cliffs):
        r = lay.rock_face(x, y)
        if not r or not hf.cells[y][x].flat:
            continue
        vx, vy = sum(DIRS[d][0] for d in r.upper()), sum(DIRS[d][1] for d in r.upper())
        hi, lo = [], []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                n = (x + dx, y + dy)
                if (dx or dy) and lay.inside(*n) and n not in cliffs and hf.cells[n[1]][n[0]].flat:
                    dot = dx * vx + dy * vy
                    (hi if dot > 0 else lo if dot < 0 else []).append(hf.cells[n[1]][n[0]].height)
        if hi and lo and max(hi) > min(lo):
            hf.cells[y][x] = Cell(rise=r.upper(), inner=len(r) == 2 and r.isupper())
    return hf, notes


def raise_rock(lay: Layout, hf: HeightFile, notes: list[str]) -> None:
    """Rock drawn as terraces (Route 103's mountain), seen from the south. A blocked tile
    showing rock is a rock face, unless it is a terrace's level top (the rules'
    heights.rock_top). Each connected top stands above the highest thing found straight
    south of it through faces (the ground at the foot, or a lower top), one level per row of
    face between them, and at least one above the foot of a side face rising to it. Faces then
    become transitions: rising the way the rules' heights.rock_face says (a direction, "ne"
    an outer corner, "NE" an inner one; a mountain's west edge rises east), else north (a
    face seen from the south); one that resolves to no rise either way (a face between two
    tops of one height, one at the map's edge) is flat, at the height of the highest flat
    next to it. A top drawn with a rock lip along its north edge (heights.rock_lip) is a level
    above what is north of it, a sheer drop. Plateaus walked on are tops like blocked ones, and a walkable gap in a south
    face below a top is stairs, rising with the face. Ledges don't change."""
    ledges = lay.ledges()
    # (a boulder is a thing on the ground, not the rock's shape)
    rock = {(x, y) for y in range(lay.h) for x in range(lay.w)
            if lay.rock(x, y) and (x, y) not in ledges and hf.cells[y][x].flat
            and (lay.rock_top(x, y) or not lay.objects(x, y) & {"boulder", "big_boulder"})}
    # plateaus walked on (Route 116's) are tops too
    rock |= {(x, y) for y in range(lay.h) for x in range(lay.w)
             if not lay.collision(x, y) and lay.rock_top(x, y) and (x, y) not in ledges and hf.cells[y][x].flat}
    tops = {p for p in rock if lay.rock_top(*p)}
    if not tops:
        return
    # walkable tiles the rules give a rock face's rise are slopes up it (Route 115's 0x233),
    # and a door into the rock is part of its face (Route 115's cave, in a south face)
    rock |= {(x, y) for y in range(lay.h) for x in range(lay.w)
             if not lay.collision(x, y) and (x, y) not in rock and lay.rocky(x, y)
             and (lay.rock_face(x, y) or "DOOR" in lay.beh(x, y))
             and (x, y) not in ledges and hf.cells[y][x].flat}
    faces = rock - tops
    # stairs: a walkable gap in a south face (one tile or more wide), a top (or more stairs:
    # a flight two rows long) straight north of each tile, face either side; they climb with
    # the face
    stairs: set[tuple[int, int]] = set()

    def gap(x, y):
        return (not lay.collision(x, y) and (x, y) not in rock and hf.cells[y][x].flat
                and ((x, y - 1) in tops or (x, y - 1) in stairs))
    for y in range(lay.h):
        x = 0
        while x < lay.w:
            if not gap(x, y):
                x += 1
                continue
            end = x
            while end + 1 < lay.w and gap(end + 1, y):
                end += 1
            if (x - 1, y) in faces and (end + 1, y) in faces:
                for sx in range(x, end + 1):
                    rock.add((sx, y))
                    faces.add((sx, y))
                    stairs.add((sx, y))
            x = end + 1
    # each lip's edges that drop: north, or as the rules' heights.lip_edges say (a corner)
    lips = {p: lay.lip_edges(*p) for p in tops if lay.rock_lip(*p)}
    region: dict[tuple[int, int], int] = {}
    regions: list[list[tuple[int, int]]] = []
    for p in sorted(tops, key=lambda p: (p[1], p[0])):
        if p in region:
            continue
        k = len(regions)
        regions.append([])
        q = deque([p])
        region[p] = k
        while q:
            x, y = q.popleft()
            regions[k].append((x, y))
            for d, (dx, dy) in DIRS.items():
                n = (x + dx, y + dy)
                # a lip's edge is a drop: no way over it, either way
                if d in lips.get((x, y), "") or OPPOSITE[d] in lips.get(n, ""):
                    continue
                if n in tops and n not in region:
                    region[n] = k
                    q.append(n)

    def below(x, y):
        """Walking south from a top over faces: the tile reached, if any faces were passed,
        and how many rows of south face or outer corner rising north it passed (at least one:
        inner corners, down the side of a gully, say nothing of how high the top is; an outer
        corner is a step of a diagonal staircase). None if it goes down along a west or east
        face (two of them in a row), the top it reaches beside that face, not below, or over
        a face rising south."""
        y0, rows, side = y, 0, 0
        y += 1
        while lay.inside(x, y) and (x, y) in faces:
            r = lay.rock_face(x, y)
            side = side + 1 if r in ("E", "W") else 0
            if side == 2 or (r and "s" in r.lower()):
                return None             # (a face rising south: what is south is higher)
            rows += r in (None, "N", "ne", "nw")
            y += 1
        return ((x, y), max(rows, 1)) if y > y0 + 1 and lay.inside(x, y) else None

    def across(f, d):
        """From face f along direction d over the faces of its run (rising the same way):
        the first tile that is no face and how many faces that passed (f's included), or
        None (the map's edge, a face rising otherwise)."""
        x, y = f
        dx, dy = DIRS[d]
        n = 1
        while True:
            x, y = x + dx, y + dy
            if not lay.inside(x, y):
                return None
            if (x, y) not in faces:
                return (x, y), n
            if lay.rock_face(x, y) != lay.rock_face(*f):
                return None
            n += 1

    # what each top stands above: the thing straight south of it through faces, and the low
    # side of every face rising towards it (a west face's foot, an east face's)
    # (how many face rows between them: a rock face rises one level per row)
    links: list[tuple[int, tuple[int, int], int]] = []
    for k, mem in enumerate(regions):
        for x, y in mem:
            b = below(x, y)
            if b is not None:
                links.append((k, *b))
    for f in sorted(faces):
        r = lay.rock_face(*f)
        if r and len(r) == 1:
            hi, lo = across(f, r.upper()), across(f, OPPOSITE[r.upper()])
            if hi and hi[0] in region and lo is not None:
                # a side face's width says nothing of its height: count it as one row
                links.append((region[hi[0]], lo[0], 1))
    # a lip stands a level above what is past its edge (a top, or the ground), as a face one
    # row tall would, the face hidden behind it in the game's view
    for (x, y), edges in sorted(lips.items()):
        for d in edges:
            n = (x + DIRS[d][0], y + DIRS[d][1])
            if lay.inside(*n) and n not in faces:
                links.append((region[(x, y)], n, 1))

    height: dict[int, float] = {}

    def lift() -> bool:
        """Each top at least as high as what it stands above; False on a loop."""
        for _ in range(len(regions) + 2):
            changed = False
            for k, lo, rows in links:
                if lo in region:
                    if region[lo] == k or region[lo] not in height:
                        continue
                    base = height[region[lo]]
                elif hf.cells[lo[1]][lo[0]].flat:
                    base = hf.cells[lo[1]][lo[0]].height
                else:
                    continue
                if height.get(k, -1e9) < base + ROCK_ROW * rows:
                    height[k] = base + ROCK_ROW * rows
                    changed = True
            if not changed:
                return True
        return False

    looped = not lift()
    # a top with nothing found below it, at the foot of a face rising to a top known (a
    # mountain's east side, stepping down to the map's edge): one row below that top
    for _ in range(len(regions)):
        below_known = {}
        for k, lo, rows in links:
            if k in height and lo in region and region[lo] not in height:
                below_known[region[lo]] = max(below_known.get(region[lo], -1e9), height[k] - ROCK_ROW * rows)
        if not below_known:
            break
        height.update(below_known)
        looped = not lift() or looped
    if looped:
        notes.append(f"{lay.name}: rock tops that rise above each other in a loop")
    for k, mem in enumerate(regions):
        if k not in height:
            notes.append(f"{lay.name}: a rock top at {mem[0]} has nothing below it")
            continue
        for x, y in mem:
            hf.cells[y][x] = Cell(height=height[k])
    # a thing standing on a top (Route 115's sign): blocked, not rock, with tops beside it
    # and no ground off the rock, stands at the height of those tops
    for y in range(lay.h):
        for x in range(lay.w):
            if (x, y) in rock or lay.walkable(x, y) or not hf.cells[y][x].flat:
                continue
            near = [(x + dx, y + dy) for dx, dy in DIRS.values() if lay.inside(x + dx, y + dy)]
            on = [hf.cells[ny][nx].height for nx, ny in near if (nx, ny) in tops]
            if len(on) >= 2 and not any(lay.walkable(nx, ny) and (nx, ny) not in rock for nx, ny in near):
                hf.cells[y][x] = Cell(height=max(on))

    # faces: the rules' way, else north, else flat
    tries = {}
    for x, y in faces:
        r = lay.rock_face(x, y)
        tries[(x, y)] = ([r] if r and r != "N" else []) + ["N"]

    def as_cell(r):
        return Cell(rise=r.upper(), inner=len(r) == 2 and r.isupper())
    for (x, y), t in tries.items():
        hf.cells[y][x] = as_cell(t.pop(0))
    def stuck(x, y):
        """Why a face doesn't resolve: ("hard", None) if it can't however its neighbours end
        up (it reaches the map's edge, or ground that doesn't rise), ("wait", the face in the
        way) if its run ends on another face still a transition (that one may yet turn flat)."""
        c = hf.cells[y][x]
        if c.corner:
            for dx, dy in DIRS.values():
                if lay.inside(x + dx, y + dy) and not hf.cells[y + dy][x + dx].flat:
                    return "wait", None
            return "hard", None
        for d in (c.rise, OPPOSITE[c.rise]):
            dx, dy = DIRS[d]
            cx, cy = x + dx, y + dy
            while lay.inside(cx, cy) and hf.cells[cy][cx].rise == c.rise:
                cx, cy = cx + dx, cy + dy
            if lay.inside(cx, cy) and not hf.cells[cy][cx].flat:
                return "wait", (cx, cy)
        return "hard", None

    def edge(x, y):
        """A face on the rock's outline, next to ground or water."""
        return any(lay.inside(x + dx, y + dy) and (x + dx, y + dy) not in rock
                   for dx in (-1, 0, 1) for dy in (-1, 0, 1))

    def flatten(x, y, far: bool = False) -> bool:
        """Make a face flat at the highest flat next to it; with far, if there is none, at
        the highest of the nearest flat rock."""
        hs = [hf.cells[y + dy][x + dx].height for dx, dy in DIRS.values()
              if lay.inside(x + dx, y + dy) and hf.cells[y + dy][x + dx].flat]
        if not hs and far:
            ring, seen = [(x, y)], {(x, y)}
            while ring and not hs:
                nxt = []
                for cx, cy in ring:
                    for dx, dy in DIRS.values():
                        n = (cx + dx, cy + dy)
                        if n in rock and n not in seen:
                            seen.add(n)
                            nxt.append(n)
                hs = [hf.cells[ny][nx].height for nx, ny in nxt if hf.cells[ny][nx].flat]
                ring = nxt
        if hs:
            hf.cells[y][x] = Cell(height=max(hs))
        return bool(hs)

    for _ in range(4 * len(faces) + 4):
        res = resolve(hf)
        bad = [(x, y) for (x, y) in faces if not hf.cells[y][x].flat
               and (res.get((x, y)) is None or res[(x, y)][1] <= res[(x, y)][0])]
        if not bad:
            break
        why = {p: stuck(*p) for p in bad}
        hard = [p for p in bad if why[p][0] == "hard"]
        changed = False
        if not hard:
            # an edge face waiting on one inside the rock (the next step of a diagonal
            # staircase, all faces): that one gives way, flat, so the edge keeps its rise
            inner = {b for p, (_, b) in why.items() if b and edge(*p) and b in faces and not edge(*b)}
            for x, y in sorted(inner):
                changed = flatten(x, y, far=True) or changed
            if changed:
                continue
        for x, y in hard or bad:
            if tries[(x, y)]:
                hf.cells[y][x] = as_cell(tries[(x, y)].pop(0))
                changed = True
                continue
            changed = flatten(x, y) or changed
        if not changed:
            # nothing flat beside them yet: the nearest flat's height
            for x, y in bad:
                hf.cells[y][x] = Cell(height=None)
            q = deque(p for p in rock if hf.cells[p[1]][p[0]].flat and hf.cells[p[1]][p[0]].height is not None)
            while q:
                x, y = q.popleft()
                for dx, dy in DIRS.values():
                    n = (x + dx, y + dy)
                    if n in rock and hf.cells[n[1]][n[0]].flat and hf.cells[n[1]][n[0]].height is None:
                        hf.cells[n[1]][n[0]] = Cell(height=hf.cells[y][x].height)
                        q.append(n)
            for x, y in bad:
                if hf.cells[y][x].height is None:
                    hf.cells[y][x] = Cell(height=0.0)

def seam_tiles(lay: Layout, other: Layout, direction: str, offset: int):
    """Pairs ((x, y) here, (x, y) there) of the tiles meeting across a connection."""
    if direction in ("up", "down"):
        for x in range(lay.w):
            ox = x - offset
            if 0 <= ox < other.w:
                yield ((x, 0), (ox, other.h - 1)) if direction == "up" else ((x, lay.h - 1), (ox, 0))
    else:
        for y in range(lay.h):
            oy = y - offset
            if 0 <= oy < other.h:
                yield ((0, y), (other.w - 1, oy)) if direction == "left" else ((lay.w - 1, y), (0, oy))


# -- checking -----------------------------------------------------------------------------------

def surface(hf: HeightFile, res, x, y) -> float | None:
    """A tile's height at its centre (a transition's middle)."""
    c = hf.at(x, y)
    if c is None:
        return None
    if c.flat:
        return c.height
    r = res.get((x, y))
    return None if r is None else r[0] + (r[1] - r[0]) * (r[2] + r[3]) / 2


def check(game: Game, lay: Layout, hf: HeightFile, files: dict[str, HeightFile]) -> list[tuple[tuple[int, int], str]]:
    errs: list[tuple[tuple[int, int], str]] = []
    if (hf.w, hf.h) != (lay.w, lay.h):
        return [((0, 0), f"the file is {hf.w}x{hf.h}, the layout {lay.w}x{lay.h}")]
    res = resolve(hf)
    pieces = lay.ledges()
    for y in range(lay.h):
        for x in range(lay.w):
            c = hf.cells[y][x]
            if not c.flat and res.get((x, y)) is None:
                errs.append(((x, y), f"transition {c.token()} has no flat tile at one of its ends"))
            elif not c.flat and not c.corner:
                lo, hi = res[(x, y)][:2]
                if hi <= lo:
                    errs.append(((x, y), f"transition {c.token()} doesn't rise ({lo:g} to {hi:g})"))
            p = pieces.get((x, y))
            if p and p[0] == "straight":
                if c.flat or c.rise != p[1]:
                    errs.append(((x, y), f"a ledge rising {p[1]}, marked {c.token()}"))
                elif res.get((x, y)) and res[(x, y)][1] - res[(x, y)][0] != LEDGE:
                    lo, hi = res[(x, y)][:2]
                    errs.append(((x, y), f"a ledge rising {hi - lo:g}, not {LEDGE}"))
            elif p and (c.flat or c.rise != p[1]):
                errs.append(((x, y), f"a ledge's {p[0]} corner rising {p[1]}, marked {c.token()}"))
            # walkable neighbours: the same height unless a transition is between them
            for dx, dy in ((1, 0), (0, 1)):
                nx, ny = x + dx, y + dy
                if not lay.inside(nx, ny):
                    continue
                n = hf.cells[ny][nx]
                if not (c.flat and n.flat and lay.walkable(x, y) and lay.walkable(nx, ny)):
                    continue
                wa, wb = lay.water(x, y), lay.water(nx, ny)
                if wa != wb:
                    land, water = (c, n) if wb else (n, c)
                    if water.height > land.height:
                        errs.append(((x, y), f"water at {water.height:g} above its shore at {land.height:g}"))
                    continue
                apart = lay.apart(x, y, nx, ny)
                if c.height != n.height:
                    # (a sheer drop the game's elevations keep the player from walking over,
                    # or along a tile's drawn edge)
                    if not lay.parted(x, y, nx, ny):
                        errs.append(((x, y), f"a step from {c.height:g} to {n.height:g} towards {(nx, ny)} with no transition"))
                elif apart:
                    errs.append(((x, y), f"the game has elevations {lay.elevation(x, y)} and "
                                         f"{lay.elevation(nx, ny)} towards {(nx, ny)}, the file one height"))
    for direction, offset, other_name in game.connections(lay.name):
        other = files.get(other_name)
        if other is None or other_name not in game.by_name:
            continue
        ol = game.layout(other_name)
        if (other.w, other.h) != (ol.w, ol.h):
            continue
        ores = resolve(other)
        for (a, b) in seam_tiles(lay, ol, direction, offset):
            if lay.walkable(*a) and ol.walkable(*b):
                ha, hb = surface(hf, res, *a), surface(other, ores, *b)
                if ha is not None and hb is not None and ha != hb:
                    errs.append((a, f"meets {other_name} {b} at {hb:g}, here {ha:g}"))
    return errs


# -- preview ------------------------------------------------------------------------------------

def colour(h: float) -> tuple[int, int, int]:
    """Low ground green, rising through yellow to brown and white; below 0 blue."""
    stops = [(-1.0, (40, 80, 200)), (0.0, (60, 150, 70)), (1.0, (200, 200, 70)), (2.0, (170, 100, 50)),
             (3.0, (230, 230, 230))]
    if h <= stops[0][0]:
        return stops[0][1]
    for (h0, c0), (h1, c1) in zip(stops, stops[1:]):
        if h <= h1:
            t = (h - h0) / (h1 - h0)
            return tuple(int(a + (b - a) * t) for a, b in zip(c0, c1))
    return stops[-1][1]


def preview(game: Game, lay: Layout, hf: HeightFile, errs, path: Path) -> None:
    sys.path.insert(0, str(ROOT / "tools"))
    from gen_tile_classes import Pair, draw_map
    from PIL import Image, ImageDraw
    p, s = lay.lay["primary_tileset"], lay.lay["secondary_tileset"]
    pair = Pair(game.decomp, {p: {"path": game.tileset_dir(p)}, s: {"path": game.tileset_dir(s)}}, p, s)
    Z = 2
    T = 16 * Z
    game_img = draw_map(pair, lay.blocks, lay.w, lay.h).resize((lay.w * T, lay.h * T), Image.NEAREST)
    hm = Image.new("RGB", (lay.w * T, lay.h * T))
    d = ImageDraw.Draw(hm)
    res = resolve(hf)
    for y in range(lay.h):
        for x in range(lay.w):
            c = hf.cells[y][x]
            x0, y0 = x * T, y * T
            if c.flat:
                col = colour(c.height)
                if not lay.walkable(x, y):
                    col = tuple(int(v * 0.7) for v in col)
                if lay.water(x, y):
                    col = tuple((v + w) // 2 for v, w in zip(col, (40, 110, 230)))
                d.rectangle([x0, y0, x0 + T - 1, y0 + T - 1], fill=col)
                d.text((x0 + 3, y0 + 2), f"{c.height:g}", fill=(0, 0, 0))
                continue
            r = res.get((x, y))
            lo, hi, a, b = r if r else (0, 0, 0, 1)
            # shade by the rise: the high side light
            for j in range(T):
                for i in range(T):
                    fx, fy = (i + 0.5) / T, (j + 0.5) / T
                    u = progress(c, fx, fy)
                    hm.putpixel((x0 + i, y0 + j), colour(lo + (hi - lo) * (a + (b - a) * u)))
            d.text((x0 + T // 2 - 4, y0 + T // 2 - 6), c.token(), fill=(0, 0, 0) if r else (255, 0, 0))
            if not lay.walkable(x, y):
                d.rectangle([x0, y0, x0 + T - 1, y0 + T - 1], outline=(90, 60, 40))
    if hf.deck:
        for y in range(lay.h):
            for x in range(lay.w):
                if hf.deck[y][x] is not None:
                    d.rectangle([x * T + 2, y * T + 2, x * T + T - 3, y * T + T - 3], outline=(255, 255, 255), width=2)
    for (x, y), _ in errs:
        for im in (game_img, hm):
            ImageDraw.Draw(im).rectangle([x * T, y * T, x * T + T - 1, y * T + T - 1], outline=(255, 0, 0), width=3)
    out = Image.new("RGB", (lay.w * T * 2 + 8, lay.h * T), (30, 30, 30))
    out.paste(game_img, (0, 0))
    out.paste(hm, (lay.w * T + 8, 0))
    path.mkdir(parents=True, exist_ok=True)
    out.save(path / f"{lay.name}_heights.png")


def progress(c: Cell, fx: float, fy: float) -> float:
    """How far up a transition tile's rise the point (fx, fy) of it is, 0..1."""
    along = {"N": 1 - fy, "S": fy, "W": 1 - fx, "E": fx}
    if not c.corner:
        return along[c.rise]
    u, v = along[c.rise[0]], along[c.rise[1]]
    return max(u, v) if c.inner else min(u, v)


# -- main ---------------------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("decomp", type=Path)
    ap.add_argument("maps", nargs="*", help="layout names (Route101); default: every one with a file")
    ap.add_argument("--seed", action="store_true", help="write a height map for each named layout without one")
    ap.add_argument("--preview", type=Path, help="write a preview image per map here (needs Pillow)")
    ap.add_argument("--dir", type=Path, default=HEIGHTS, help="the height maps' folder")
    args = ap.parse_args()
    game = Game(args.decomp)
    files = {p.stem: HeightFile.read(p) for p in sorted(args.dir.glob("*.txt"))}
    names = args.maps or sorted(files)
    for n in names:
        if n not in game.by_name:
            raise SystemExit(f"no layout {n}")

    if args.seed:
        # in order, each next to the maps already done where it can be, so seams meet
        todo = [n for n in names if n not in files]
        while todo:
            def known_neighbours(n):
                return sum(1 for _, _, o in game.connections(n) if o in files)
            todo.sort(key=lambda n: -known_neighbours(n))
            n = todo.pop(0)
            lay = game.layout(n)
            fixed = {}
            for direction, offset, other in game.connections(n):
                if other in files:
                    ol = game.layout(other)
                    ores = resolve(files[other])
                    for a, b in seam_tiles(lay, ol, direction, offset):
                        if lay.walkable(*a) and ol.walkable(*b):
                            h = surface(files[other], ores, *b)
                            if h is not None:
                                fixed[a] = h
            hf, notes = seed(lay, fixed)
            files[n] = hf
            hf.write(args.dir / f"{n}.txt", n)
            print(f"seeded {n}")
            for note in notes:
                print("  " + note)

    bad = 0
    for n in names:
        lay = game.layout(n)
        hf = files.get(n)
        if hf is None:
            print(f"{n}: no height map")
            bad += 1
            continue
        errs = check(game, lay, hf, files)
        for (x, y), msg in errs:
            print(f"{n} ({x}, {y}): {msg}")
        bad += len(errs)
        if args.preview:
            preview(game, lay, hf, errs, args.preview)
    outdoor = {l for l, ms in game.layouts_of_maps().items()
               if any(m.get("map_type") in ("MAP_TYPE_TOWN", "MAP_TYPE_CITY", "MAP_TYPE_ROUTE", "MAP_TYPE_OCEAN_ROUTE")
                      for m in ms)}
    missing = sorted(outdoor - set(files))
    print(f"{len(files)} height maps; {len(missing)} outdoor layouts without one")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
