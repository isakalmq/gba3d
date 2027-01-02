"""Ground classes: what each part of the ground is (grass, sand, a path, cobbles, a wooden
deck ...), by tileset and metatile, a class per quarter of a metatile (grounds_<game>.json).

The game has no such thing: most ground is MB_NORMAL, and a metatile's graphics are all
that tell grass from paving. The table is data, edited by hand; `seed` fills in guesses.

  python3 tools/heights/grounds.py seed ../pokeemerald     # guess the unlisted metatiles

The file holds:
  "classes":   {name: "#rrggbb"}, the classes, in order, with a plain colour each for a
               rough 3D look. A dotted name ("paving.brick") belongs to a family
               ("paving"), so a view without a look for it can use the family's.
  "behaviors": {MB_...: class}, the game's own word where it has one (tall grass, sand,
               water); these win over the colours when seeding.
  "sand_edges": sides of water metatiles with a sandy bank, by tileset and metatile.
  "fill_last": [family, ...], classes that only fill in ground the others can't reach
               (water: a tree by a pond stands on the grass, not in the pond).
  "see_through": [family, ...], the objects (object_types.json) whose own metatiles show the
               ground they stand on: a fence, between its bars (edges.Outlines.behind).
  "grows_on":  {family: [class, ...]}: the objects painted over the ground they stand on, which
               shows round them, and the grounds to look for there by the colour of their
               `examples`: a tree by a street stands on lawn (edges.Outlines.around). Where the
               artwork misleads, list the object's metatile under "tilesets".
  "edges":     {class: [class, ...]}: the grounds a class's metatiles can show along their
               sides, with a line between them that edges.py takes from the artwork.
  "fades":     {class: ["#rrggbb", ...]}: the colours its edge fades into those grounds with.
               Along a side they count as the ground outside, or a strip of it a few pixels
               wide between two fields would be lost.
  "examples":  {class: ["tileset 0xMID", ...]}, metatiles that are all of a class: `seed`
               matches the rest against their colours. "tileset 0xMID ne" is one quarter of a
               metatile, for a ground that fills none.
  "tilesets":  {tileset: {"0x1a2": class, "0x1a3": [nw, ne, sw, se]}}: a metatile's class,
               or one per quarter (null: not known). "covered" means something stands on
               the ground there; like a blocked tile or a cliff, its ground is the ground
               around it (resolve()).
  "maps":      {map: {metatile: class or quarters}}: map-specific overrides, including the stone
               on isolated cliffs. Keys can group ids and ranges as in styles.py.
  "blocked":   the same, for what a map's blocked tiles stand on where the ground around them
               is the wrong guess: the lawn behind a building with a path to its front door.

Seeding only looks at walkable metatiles of outdoor maps, and only at what's drawn under
people (a "covered" metatile's two layers, else its lower one: what's drawn over them, like
a tree's crown or a roof's eaves, isn't ground). A quarter
is matched to the class of the example quarter most like it in which colours it has and how
much of each (not where they are); too unlike all of them, it is left unknown for a person
to decide. Entries already in the table are kept.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import NamedTuple

import roles as RO

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mapviewer"))  # bridge.py, rom.py

GROUNDS_JSON = Path(__file__).resolve().parent / "grounds_bpee.json"
LOOKS_JSON = Path(__file__).resolve().parents[2] / "native/data/ground_looks.json"
COVERED = "covered"  # something stands on it: its ground is its surroundings'
NONE = "none"  # no ground known anywhere near
QUARTERS = 4  # nw, ne, sw, se
QUARTER_NAMES = ("nw", "ne", "sw", "se")
LAYER_COVERED = 1  # a metatile's layer type (its attributes >> 12) with both layers under people
MATCH_LIMIT = 28.0  # mean colour distance (0-255 per channel) beyond which a quarter stays unknown


def family(name: str) -> str:
    return name.split(".", 1)[0]


def is_sand(c: str | None) -> bool:
    return c is not None and family(c) == "sand"


class GroundTable:
    def __init__(self, path: Path = GROUNDS_JSON):
        self.path = Path(path)
        d = self.raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.classes: dict[str, str] = d["classes"]
        self.names: list[str] = list(self.classes)
        for c in (COVERED, NONE):
            if c not in self.classes:
                raise ValueError(f'{self.path.name}: the classes must include "{c}"')
        self.behaviors: dict[str, str] = d.get("behaviors", {})
        self.examples: dict[str, list[str]] = d.get("examples", {})
        self.edges, self.grows_on = d.get("edges", {}), d.get("grows_on", {})
        self.fades = {
            c: {tuple(bytes.fromhex(v.removeprefix("#"))) for v in colours} for c, colours in d.get("fades", {}).items()
        }
        looks = json.loads(LOOKS_JSON.read_text(encoding="utf-8"))["looks"]
        self.stone = {c for c, look in looks.items() if look.get("stone")}  # bare rock
        self.fill_last, self.see_through = set(d.get("fill_last", [])), set(d.get("see_through", []))
        # Sides of a water metatile whose artwork includes a strip of beach.
        self.sand_edges = {
            ts: {int(k, 16): v for k, v in edges.items()} for ts, edges in d.get("sand_edges", {}).items()
        }

        def metatiles(key: str) -> dict[str, dict[int, list[str | None]]]:
            from styles import parse_ranges

            return {
                name: {
                    mid: (v if isinstance(v, list) else [v] * QUARTERS)
                    for k, v in entries.items()
                    for lo, hi in parse_ranges(k)
                    for mid in range(lo, hi + 1)
                }
                for name, entries in d.get(key, {}).items()
            }

        self.tilesets = metatiles("tilesets")
        self.maps = metatiles("maps")
        self.blocked = metatiles("blocked")
        used = list(self.behaviors.values()) + list(self.examples) + list(self.edges) + list(self.fades)
        used += [c for others in [*self.edges.values(), *self.grows_on.values()] for c in others]
        for entries in (self.tilesets, self.maps, self.blocked):
            for name, tiles in entries.items():
                for mid, qs in tiles.items():
                    if len(qs) != QUARTERS:
                        raise ValueError(f"{name} {mid:#05x}: a metatile has {QUARTERS} quarters, not {len(qs)}")
                    used.extend(c for c in qs if c is not None)
        for c in used:
            if c not in self.classes:
                raise ValueError(f'unknown ground class "{c}" (known: {", ".join(self.names)})')

    def of_metatile(self, tileset: str, mid: int, map_name: str = "") -> list[str | None] | None:
        override = self.maps.get(map_name, {}).get(mid)
        if override is not None:
            return override
        return self.tilesets.get(tileset, {}).get(mid)

    def save(self) -> None:
        def entry(qs):
            return qs[0] if all(q == qs[0] for q in qs) else qs

        out = {k: v for k, v in self.raw.items() if k != "tilesets"}
        out["tilesets"] = {
            ts: {f"{mid:#05x}": entry(qs) for mid, qs in sorted(t.items())}
            for ts, t in sorted(self.tilesets.items())
            if t
        }
        text = json.dumps(out, indent=1)
        self.path.write_text(text + "\n", encoding="utf-8")


def tile_quarters(table: GroundTable, maps, m, roles: list[str | None] | None = None) -> list[str | None]:
    """Each quarter's class as the table says, before resolve(): a grid twice the map's size
    each way, row-major. None where the ground isn't known: a blocked tile the table's
    "blocked" doesn't list, a cliff's face or corner (by the tile's role in `roles`, the height
    solver's; a lip has the ground on top of the cliff), something covering the ground, or a metatile the table doesn't list (its
    behaviour's class then, if it has one)."""
    import rom as R

    pri, sec = maps.data.tileset_name(m.primary), maps.data.tileset_name(m.secondary)
    w, h = m.width, m.height
    out: list[str | None] = [None] * (4 * w * h)
    for y in range(h):
        for x in range(w):
            i = y * w + x
            lip = bool(roles) and RO.surface_class(roles[i]) == RO.LIP
            if roles and RO.is_cliff(roles[i]) and not lip:
                continue
            mid = m.metatile(x, y)
            if maps.classify(m, x, y) == R.BLOCKED and not lip:
                qs = table.blocked.get(m.name, {}).get(mid, [None] * QUARTERS)
            else:
                qs = table.of_metatile(pri if mid < R.METATILES_IN_PRIMARY else sec, mid, m.name)
            if qs is None:
                beh = table.behaviors.get(maps.data.behavior_names.get(m.behavior(x, y), ""))
                qs = [beh] * QUARTERS
            for q, c in enumerate(qs):
                out[(2 * y + q // 2) * 2 * w + 2 * x + q % 2] = None if c == COVERED else c
    return out


def resolve(quarters: list[str | None], w: int, h: int, last: set[str] = frozenset(), levels=None) -> list[str]:
    """Fill each unknown cell of a w x h grid (row-major) with the ground around it: in
    rings outward from the known cells, each takes the commonest class among its known
    neighbours (four-way; ties to the class first in sorted order). Classes of the families
    in `last` (water: a tree by a pond stands on the grass behind it, not in the pond)
    only fill what the others can't reach. With levels, only equal-height neighbours vote.
    Cells with no known ground in reach are NONE.
    The bridge's fill_ground does it (bridge.py), the same fill the game's 3D view uses."""
    import bridge

    names = sorted({c for c in quarters if c is not None})
    index = {n: i for i, n in enumerate(names)}
    cells = [index[c] if c is not None else -1 for c in quarters]
    filled = bridge.fill_ground(cells, w, h, [(n, family(n) in last) for n in names], levels)
    return [names[c] if c >= 0 else NONE for c in filled]


def beside_edges(quarters: list[str | None], w: int, sides, levels=None) -> list[str | None]:
    """`quarters` (2w wide) with the unknown ones that a tile's artwork says something of
    filled in: past the edge of a path that ends in lawn is lawn, though the quarter next to
    it is path. `sides`: each tile's edges.outer_sides(), or None."""
    out = list(quarters)
    qw = 2 * w
    for i, c in enumerate(quarters):
        if c is not None:
            continue
        x, y = i % qw, i // qw
        votes: list[str] = []
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            j = ny * qw + nx
            if not (0 <= nx < qw and 0 <= j < len(quarters)) or (levels and levels[i] != levels[j]):
                continue
            tile = sides[ny // 2 * w + nx // 2]
            # a neighbour in the same tile isn't across its side
            if tile is None or (nx // 2, ny // 2) == (x // 2, y // 2):
                continue
            if cls := tile[ny % 2 * 2 + nx % 2][0 if ny == y else 1]:
                votes.append(cls)
        if votes:
            out[i] = max(sorted(set(votes)), key=votes.count)
    return out


class Artwork(NamedTuple):
    """What the pixels of a map's metatiles say of its ground (edges.Outlines.artwork())."""

    sides: list  # each tile's outer sides (beside_edges)
    drawn: list[str | None]  # by quarter: what its outline, or the ground behind a fence, mostly is
    trees: list[str | None]  # by quarter: the ground that shows round a tree


def under_trees(table: GroundTable, filled: list[str], trees: list[str | None]) -> list[str | None]:
    """The ground under each quarter with a tree: what shows round it (`trees`), but where the
    ground around (`filled`) is another kind of the same (thick or long grass), that one: the few
    pixels round a tree can't tell those apart."""
    told_apart = {c for grounds in table.grows_on.values() for c in grounds}
    return [
        f if t and family(f) == family(t) and f not in told_apart else t  # None without a tree
        for f, t in zip(filled, trees)
    ]


def map_grounds(
    table: GroundTable, maps, m, roles: list[str | None] | None = None, heights=None, art: Artwork | None = None
) -> tuple[list[str | None], list[str]]:
    """A map's ground classes per quarter (2w x 2h, row-major): as the table knows them
    (None: unknown), and resolved. With its artwork, a path's edge and a fence's ground are known
    too, what stands beside a path stands on the ground the path ends in, and a tree on the ground
    round it."""
    known = tile_quarters(table, maps, m, roles)
    w, h = 2 * m.width, 2 * m.height
    levels = None
    if heights is not None:
        levels = [heights[y // 2 * m.width + x // 2] for y in range(h) for x in range(w)]
    if art is None:
        return known, resolve(known, w, h, table.fill_last, levels)
    known = [c or d for c, d in zip(known, art.drawn)]
    seeds = beside_edges(known, m.width, art.sides, levels)
    trees = under_trees(table, resolve(seeds, w, h, table.fill_last, levels), art.trees)
    known = [c or t for c, t in zip(known, trees)]
    seeds = [c or s for c, s in zip(known, seeds)]
    return known, resolve(seeds, w, h, table.fill_last, levels)


def layered_grounds(table, maps, m, result, tops, art: Artwork | None = None):
    """Use the same solved layers for the map viewer and the game data."""
    import patterns as P

    grid = result.grid
    known, classes = map_grounds(table, maps, m, grid.roles, result.heights, art)
    tileset = P.tileset_of(maps, m)

    def on_top(mid):
        """What grows or lies on a cliff's lip: None where it is bare rock, as the rest of the cliff."""
        return [None if c in table.stone else c for c in table.of_metatile(tileset(mid), mid, m.name) or [None]]

    coast = dict(P.coastal_rocks(maps, m, result, tops, table.sand_edges, on_top))

    def on_sand(x, y):
        """Whether a piece of a coast's rock looks out over sand at its own level, with no water by it:
        then it stands in that sand like any cliff."""
        out = [P.SIDES[d] for d in set(P.SIDES) - P.open_sides(grid.roles[grid.at(x, y)])]
        beside = [(x + dx, y + dy) for dx, dy in out if 0 <= x + dx < m.width and 0 <= y + dy < m.height]
        around = [(a, b) for a in range(x - 1, x + 2) for b in range(y - 1, y + 2)]
        sandy = any(
            is_sand(classes[(2 * b + q // 2) * 2 * m.width + 2 * a + q % 2]) for a, b in beside for q in range(4)
        )
        level = all(result.height(*t) == result.height(x, y) for t in beside)
        dry = not any(grid.water(a, b) for a, b in around if 0 <= a < m.width and 0 <= b < m.height)
        return sandy and level and dry

    coast = {t: rock for t, rock in coast.items() if not on_sand(*t)}
    for y in range(m.height):
        for x in range(m.width):
            mid = m.metatile(x, y)
            own = table.of_metatile(tileset(mid), mid, m.name)
            override = table.maps.get(m.name, {}).get(mid)
            for q, sides in enumerate(("nw", "ne", "sw", "se")):
                i = (2 * y + q // 2) * 2 * m.width + 2 * x + q % 2
                # A map can specify the stone of a dry bank or an isolated
                # cliff. Water formations and beach edges keep their own material.
                stone = override[q] if override and override[q] not in (None, COVERED) else "rock"
                if (x, y) in grid.formation.cuts:
                    classes[i] = "rock"
                elif (x, y) in coast:
                    _, wet, edges = coast[x, y]
                    classes[i] = "rock" if wet else "sand" if edges.intersection(sides) else stone
                elif classes[i] == NONE:
                    # An isolated ridge can have no walkable seed at its level.
                    # Use its own artwork before falling back to the tile colour.
                    if RO.is_cliff(grid.roles[grid.at(x, y)]):
                        classes[i] = stone
                    elif own and own[q] and own[q] != COVERED:
                        classes[i] = own[q]
    return known, classes, coast


def under_people(gfx, attributes, pri: str, sec: str, mid: int) -> list[tuple[int, int, int]]:
    """What a metatile draws under people: both layers of a covered one (layer type 1), else
    only the lower one. `attributes` are its own tileset's."""
    import rom as R

    i = mid if mid < R.METATILES_IN_PRIMARY else mid - R.METATILES_IN_PRIMARY
    covered = i < len(attributes) and attributes[i] >> 12 == LAYER_COVERED
    return gfx.metatile(pri, sec, mid, layers=2 if covered else 1)


# -- seeding --


def parse_example(example: str) -> tuple[str, int, list[int]]:
    """An entry of `examples`: its tileset, its metatile and the quarters it stands for."""
    ts, mid, *quarter = example.split()
    return ts, int(mid, 16), [QUARTER_NAMES.index(q) for q in quarter] or list(range(QUARTERS))


def quarter_pixels(px: list[tuple[int, int, int]], q: int) -> list[tuple[int, int, int]]:
    ox, oy = q % 2 * 8, q // 2 * 8
    return [px[(oy + y) * 16 + ox + x] for y in range(8) for x in range(8)]


def _signature(pixels) -> list[tuple[int, int, int]]:
    """A quarter's pixels sorted by brightness: two quarters with the same colours in the
    same amounts have the same signature, however the pixels are arranged."""
    return sorted(pixels, key=lambda c: (2 * c[0] + 5 * c[1] + c[2], c))


def _distance(a, b) -> float:
    """How unlike two signatures are: the mean colour distance between their pixels, the
    darkest of one against the darkest of the other and so on."""
    return sum(((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2) ** 0.5 for p, q in zip(a, b)) / len(a)


def seed(root: Path, table: GroundTable, log=print) -> int:
    """Guess classes for the walkable metatiles of outdoor maps that the table doesn't list."""
    import decomp
    import export
    import heights as H
    import rom as R
    import tilegfx

    maps = decomp.DecompMaps(root)
    roles = H.RoleTable()
    gfx = tilegfx.TileGraphics(root)
    headers = export.map_headers(root)
    pairs: dict[str, tuple[str, str]] = {}  # a tileset with a partner to draw it with
    used: dict[tuple[str, int], str] = {}  # walkable metatile -> its behaviour
    for name in sorted(maps.list()):
        if headers[name]["map_type"] not in export.OUTDOOR:
            continue
        m = maps.read(name)
        g = roles.grid(maps, m)
        pri, sec = maps.data.tileset_name(m.primary), maps.data.tileset_name(m.secondary)
        pairs.setdefault(pri, (pri, sec))
        pairs.setdefault(sec, (pri, sec))
        for y in range(m.height):
            for x in range(m.width):
                if maps.classify(m, x, y) == R.BLOCKED:
                    continue
                if RO.is_cliff(g.roles[y * m.width + x]):
                    continue
                mid = m.metatile(x, y)
                ts = pri if mid < R.METATILES_IN_PRIMARY else sec
                used[(ts, mid)] = maps.data.behavior_names.get(m.behavior(x, y), "")

    def lower(ts: str, mid: int):
        return under_people(gfx, maps._attributes(ts), *pairs[ts], mid)

    refs: list[tuple[list, str]] = []  # every quarter of every example
    for cls, examples in table.examples.items():
        for ex in examples:
            ts, mid, quarters = parse_example(ex)
            if ts not in pairs:
                raise ValueError(f'example "{ex}" of {cls}: tileset {ts} isn\'t used by an outdoor map')
            px = lower(ts, mid)
            refs += [(_signature(quarter_pixels(px, q)), cls) for q in quarters]

    added, unknown = 0, 0
    for (ts, mid), beh in sorted(used.items()):
        if mid in table.tilesets.get(ts, {}):
            continue
        if beh in table.behaviors:
            qs = [table.behaviors[beh]] * QUARTERS
        else:
            px = lower(ts, mid)
            qs = []
            for q in range(QUARTERS):
                sig = _signature(quarter_pixels(px, q))
                best = min(((_distance(sig, r), c) for r, c in refs), default=None)
                qs.append(best[1] if best and best[0] <= MATCH_LIMIT else None)
            unknown += qs.count(None)
        table.tilesets.setdefault(ts, {})[mid] = qs
        added += 1
    log(f"{unknown} quarter(s) matched no class closely enough; they stay unknown (null)")
    return added


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("seed", help="add guesses for walkable metatiles the table doesn't list")
    s.add_argument("decomp", type=Path, help="a pokeemerald checkout")
    s.add_argument("--table", type=Path, default=GROUNDS_JSON)
    args = ap.parse_args()
    table = GroundTable(args.table)
    n = seed(args.decomp, table)
    table.save()
    print(f"added {n} metatile(s) to {args.table}")
    return 0


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mapviewer"))
    raise SystemExit(main())
