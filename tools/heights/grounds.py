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
  "fill_last": [family, ...], classes that only fill in ground the others can't reach
               (water: a tree by a pond stands on the grass, not in the pond).
  "examples":  {class: ["tileset 0xMID", ...]}, metatiles that are all of a class: `seed`
               matches the rest against their colours.
  "blocked":   {tileset: {"0x1a2": class}}: metatiles whose ground is drawn though people
               can't stand on them, such as the rock on top of a brown rock; they keep this
               class even where they're blocked or a cliff, instead of the ground around.
  "tilesets":  {tileset: {"0x1a2": class, "0x1a3": [nw, ne, sw, se]}}: a metatile's class,
               or one per quarter (null: not known). "covered" means something stands on
               the ground there; like a blocked tile or a cliff, its ground is the ground
               around it (resolve()).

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
from collections import Counter
from pathlib import Path

GROUNDS_JSON = Path(__file__).resolve().parent / "grounds_bpee.json"
COVERED = "covered"     # something stands on it: its ground is its surroundings'
NONE = "none"           # no ground known anywhere near
QUARTERS = 4            # nw, ne, sw, se
LAYER_COVERED = 1       # a metatile's layer type (its attributes >> 12) with both layers under people
MATCH_LIMIT = 28.0      # mean colour distance (0-255 per channel) beyond which a quarter stays unknown


def family(name: str) -> str:
    return name.split(".", 1)[0]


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
        self.fill_last: set[str] = set(d.get("fill_last", []))
        self.tilesets: dict[str, dict[int, list[str | None]]] = {}
        for ts, t in d.get("tilesets", {}).items():
            self.tilesets[ts] = {int(k, 16): (v if isinstance(v, list) else [v] * QUARTERS) for k, v in t.items()}
        # rock people don't stand on but whose ground is drawn (the top of a rock): where
        # it's blocked or a cliff, its ground isn't the ground around it
        self.blocked: dict[str, dict[int, list[str | None]]] = {}
        for ts, t in d.get("blocked", {}).items():
            if ts.startswith("_"):
                continue
            self.blocked[ts] = {int(k, 16): (v if isinstance(v, list) else [v] * QUARTERS) for k, v in t.items()}
        used = list(self.behaviors.values()) + list(self.examples)
        used += [c for tables in (self.tilesets, self.blocked) for t in tables.values() for qs in t.values()
                 for c in qs if c is not None]
        for ts, t in [*self.tilesets.items(), *self.blocked.items()]:
            for mid, qs in t.items():
                if len(qs) != QUARTERS:
                    raise ValueError(f"{ts} {mid:#05x}: a metatile has {QUARTERS} quarters, not {len(qs)}")
        for c in used:
            if c not in self.classes:
                raise ValueError(f'unknown ground class "{c}" (known: {", ".join(self.names)})')

    def of_metatile(self, tileset: str, mid: int) -> list[str | None] | None:
        return self.tilesets.get(tileset, {}).get(mid)

    def save(self) -> None:
        def entry(qs):
            return qs[0] if all(q == qs[0] for q in qs) else qs
        out = {k: v for k, v in self.raw.items() if k != "tilesets"}
        out["tilesets"] = {ts: {f"{mid:#05x}": entry(qs) for mid, qs in sorted(t.items())}
                           for ts, t in sorted(self.tilesets.items()) if t}
        text = json.dumps(out, indent=1)
        self.path.write_text(text + "\n", encoding="utf-8")


def tile_quarters(table: GroundTable, maps, m, roles: list[str | None] | None = None) -> list[str | None]:
    """Each quarter's class as the table says, before resolve(): a grid twice the map's size
    each way, row-major. None where the ground isn't known: a blocked tile, a cliff (a tile
    with a cliff role in `roles`, the height solver's), something covering the ground, or a
    metatile the table doesn't list (its behaviour's class then, if it has one). The table's
    "blocked" metatiles take its class there whatever they are (the top of a rock)."""
    import rom as R
    import styles as ST
    pri, sec = maps.data.tileset_name(m.primary), maps.data.tileset_name(m.secondary)
    w, h = m.width, m.height
    out: list[str | None] = [None] * (4 * w * h)
    for y in range(h):
        for x in range(w):
            i = y * w + x
            mid = m.metatile(x, y)
            ts = pri if mid < R.METATILES_IN_PRIMARY else sec
            if mid in table.blocked.get(ts, {}):
                for q, c in enumerate(table.blocked[ts][mid]):
                    out[(2 * y + q // 2) * 2 * w + 2 * x + q % 2] = c
                continue
            walk = maps.classify(m, x, y)
            if walk == R.BLOCKED:
                continue
            if roles and any(p.startswith(ST.CLIFF_ROLES) for p in (roles[i] or "").split("+")):
                continue
            qs = table.of_metatile(ts, mid)
            if qs is None:
                beh = table.behaviors.get(maps.data.behavior_names.get(m.behavior(x, y), ""))
                qs = [beh] * QUARTERS
            for q, c in enumerate(qs):
                out[(2 * y + q // 2) * 2 * w + 2 * x + q % 2] = None if c == COVERED else c
    return out


def resolve(quarters: list[str | None], w: int, h: int, last: set[str] = frozenset()) -> list[str]:
    """Fill each unknown cell of a w x h grid (row-major) with the ground around it: in
    rings outward from the known cells, each takes the commonest class among its known
    neighbours (four-way; ties to the class first in sorted order). Classes of the families
    in `last` (water: a tree by a pond stands on the grass behind it, not in the pond)
    only fill what the others can't reach. Cells with no known ground in reach are NONE."""
    out = list(quarters)
    _fill(out, w, h, lambda c: c is not None and family(c) not in last)
    _fill(out, w, h, lambda c: c is not None)
    return [c if c is not None else NONE for c in out]


def _fill(out: list[str | None], w: int, h: int, spreads) -> None:
    """resolve()'s rings, from the cells whose class `spreads`."""
    frontier = [i for i, c in enumerate(out) if c is None and any(
        spreads(out[j]) for j in _neighbours(i, w, h))]
    seen = set(frontier)
    while frontier:
        assigned = {}
        for i in frontier:
            votes = Counter(out[j] for j in _neighbours(i, w, h) if spreads(out[j]))
            best = max(votes.values())
            assigned[i] = min(c for c, n in votes.items() if n == best)
        for i, c in assigned.items():
            out[i] = c
        nxt = []
        for i in frontier:
            for j in _neighbours(i, w, h):
                if out[j] is None and j not in seen:
                    seen.add(j)
                    nxt.append(j)
        frontier = nxt


def _neighbours(i: int, w: int, h: int):
    x, y = i % w, i // w
    if x > 0:
        yield i - 1
    if x < w - 1:
        yield i + 1
    if y > 0:
        yield i - w
    if y < h - 1:
        yield i + w


def map_grounds(table: GroundTable, maps, m, roles: list[str | None] | None = None) -> tuple[list[str | None], list[str]]:
    """A map's ground classes per quarter (2w x 2h, row-major): as the table knows them
    (None: unknown), and resolved."""
    known = tile_quarters(table, maps, m, roles)
    return known, resolve(known, 2 * m.width, 2 * m.height, table.fill_last)


# -- seeding --

def _quarter_pixels(px: list[tuple[int, int, int]], q: int) -> list[tuple[int, int, int]]:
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
    import styles as ST
    import tilegfx

    maps = decomp.DecompMaps(root)
    roles = H.RoleTable()
    gfx = tilegfx.TileGraphics(root)
    headers = export.map_headers(root)
    pairs: dict[str, tuple[str, str]] = {}     # a tileset with a partner to draw it with
    used: dict[tuple[str, int], str] = {}      # walkable metatile -> its behaviour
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
                if any(p.startswith(ST.CLIFF_ROLES) for p in (g.roles[y * m.width + x] or "").split("+")):
                    continue
                mid = m.metatile(x, y)
                ts = pri if mid < R.METATILES_IN_PRIMARY else sec
                used[(ts, mid)] = maps.data.behavior_names.get(m.behavior(x, y), "")

    def lower(ts: str, mid: int):
        """What's drawn under people: both layers of a covered metatile (layer type 1),
        else only the lower one (the upper is drawn over them)."""
        pri, sec = pairs[ts]
        attrs = maps._attributes(ts)
        i = mid if mid < R.METATILES_IN_PRIMARY else mid - R.METATILES_IN_PRIMARY
        covered = i < len(attrs) and attrs[i] >> 12 == LAYER_COVERED
        return gfx.metatile(pri, sec, mid, layers=2 if covered else 1)

    refs: list[tuple[list, str]] = []     # every quarter of every example
    for cls, examples in table.examples.items():
        for ex in examples:
            ts, mid = ex.split()
            if ts not in pairs:
                raise ValueError(f'example "{ex}" of {cls}: tileset {ts} isn\'t used by an outdoor map')
            px = lower(ts, int(mid, 16))
            refs += [(_signature(_quarter_pixels(px, q)), cls) for q in range(QUARTERS)]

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
                sig = _signature(_quarter_pixels(px, q))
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
