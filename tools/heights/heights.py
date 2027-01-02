#!/usr/bin/env python3
"""Height solver prototype: works out how high every tile of a map stands from what its
metatiles say about the tiles beside them. See docs/height-solver.md.

  python3 tools/heights/heights.py --decomp ../pokeemerald --map ROUTE114
  python3 tools/heights/heights.py --rom emerald.gba --map ROUTE114

Prints the solved heights (in half-steps) and every constraint the solver had to bend.
Maps come from a pokeemerald checkout, a ROM, or (with neither) the map viewer's fake ROM.
Needs scipy (pip install scipy).

How it works, in short:
  - Each metatile has a *role* (roles_<game>.json). A role makes claims about the tile's edges:
    "the tile north of me is 2 half-steps higher" (a south-facing cliff row), "the tile I
    drop to is 0 or 1 lower, preferably 1" (a ledge), and so on.
  - Every pair of neighbouring tiles becomes one or more *terms*: a wanted range for the
    difference h(b) - h(a), and a cost per half-step outside it.
  - The solver picks integer heights with the lowest total cost (a linear program; its
    constraints are differences, so the optimum is whole half-steps without integer solving).
  - Terms between walkable tiles cost more, so whatever has to give way does so off the path.
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import math
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import overpasses as OV  # noqa: E402
import patterns as P  # noqa: E402
import roles as RO  # noqa: E402
from objects import ObjectTable  # noqa: E402

N, E, S, W = "N", "E", "S", "W"
DIRS = (N, E, S, W)
VEC = {N: (0, -1), E: (1, 0), S: (0, 1), W: (-1, 0)}
OPP = {N: S, S: N, E: W, W: E}
INF = math.inf

# Cost per half-step a term is bent, cheapest first. A hard term still has a cost (a big
# one) so a contradictory map solves anyway and the report says where it broke.
COST = {
    "smooth": 1,  # an unknown tile differs from a neighbour
    "corner.prefer": 2,  # a corner tile is a step off a neighbour (it usually is: that's its job)
    "smooth.hidden": 5,  # two unknown tiles differ by a full step (a cliff hidden in trees)
    "ledge.prefer": 20,  # a ledge drops 0 instead of half a step (drawn as a mound)
    "ledge.level": 500,  # the ground below one connected ledge isn't all level
    "pattern.level": 500,  # water around a formation isn't all level
    "lip.prefer": 50,  # a drop of unknown size is more than one step
    "side.prefer": 100,  # an east/west face rises more than one step (a steeper hill)
    "corner.steep": 100,  # a corner's high side is more than a step up (a taller cliff)
    "ridge": 100,  # the two sides of a ridge (faces or lips back to back) are not level
    "deck.level": 500,  # the ends of one bridge aren't all level
    "water.level": 1_000_000,  # one rigid object spanning several water tiles
    "hard": 10_000,  # anything else: flats, south faces, the ranges of ledges and lips
}
WALK_FACTOR = 4  # cost x WALK_FACTOR per walkable tile the term joins
EPSILON = 1e-3  # per half-step of height: keeps unconstrained ground low


# -- roles -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Claim:
    """What a tile says about the neighbour across one edge: h(neighbour) - h(tile), in
    half-steps, lies in [lo, hi] (hard), preferably no more than `soft_hi` (soft, kind +
    '.steep'), and preferably `prefer` (soft, kind + '.prefer')."""

    kind: str
    lo: float
    hi: float
    prefer: int
    soft_hi: float | None = None


def _face(_d):
    return Claim("face", 2, 2, 2)  # a south face row: the tile behind is one step up


def _side(_d):
    return Claim("side", 2, INF, 2)  # an east/west face: one step up, more if it must


def _lip(_d):
    return Claim("lip", -INF, -2, -2)  # a drop of at least one step


def _ledge(_d):
    return Claim("ledge", -2, 0, -1)  # a ledge: half a step down; none, or a full step, if it must


def _corner_high(prefer):
    return Claim("corner", 0, INF, prefer, 2)  # toward the high ground: level, or up (more than a step only if it must)


def _corner_low():
    return Claim("corner", -INF, 0, 0)  # away from it: level, or down (any drop)


def _build_roles() -> dict[str, dict[str, Claim]]:
    roles: dict[str, dict[str, Claim]] = {"flat": {}, "water": {}}
    # face_<looks>: a face looking south rises across its north edge, and so on. A face
    # looking north can't be seen from the GBA's camera; its top is a lip.
    roles["face_s"] = {N: _face(N)}
    # a door in a south face (a building's front, a cave mouth): it rises like the face
    # around it, but the player walks into it. Heights treat it as a face; the role is
    # kept apart so the client can let the player through.
    roles["door_s"] = {N: _face(N)}
    roles["face_e"] = {W: _side(W)}
    roles["face_w"] = {E: _side(E)}
    for d, name in ((N, "n"), (E, "e"), (S, "s"), (W, "w")):
        roles[f"lip_{name}"] = {d: _lip(d)}  # lip_<drops toward>
        roles[f"ledge_{name}"] = {d: _ledge(d)}  # ledge_<drops toward>
    # Corners, where a south face meets a side face, named for the diagonal that points
    # into the high ground. Each neighbour on the high side is level or higher, more
    # than a step only if it must (corner.steep: a rock two steps tall), each one on the low side level or lower, by any amount (the diagonal edge
    # of a plateau three steps high drops past it: Route 113 at 87,0); a corner several
    # tiles big (faces two steps high) steps across its tiles. What they prefer differs:
    #  - corner_in_<..>: an inner corner, the cliff bending around low ground. The high
    #    ground is beside it on two sides, a step up (like the tile above a south face):
    #    high ground north and east is corner_in_ne.
    #  - corner_out_<..>: a plateau's own corner. Its neighbours are the feet of the two
    #    faces and the low ground, all level; the plateau only touches it diagonally. A
    #    plateau's south-east corner is corner_out_nw.
    for ns, ew in ((N, E), (N, W), (S, E), (S, W)):
        diag = f"{ns.lower()}{ew.lower()}"
        for kind, prefer in (("in", 2), ("out", 0)):
            roles[f"corner_{kind}_{diag}"] = {
                d: (_corner_high(prefer) if d in (ns, ew) else _corner_low()) for d in DIRS
            }
    return roles


ROLES = _build_roles()
KNOWN_TILE_ROLES = set(ROLES)


def role_claims(role: str) -> dict[str, list[Claim]]:
    """Claims of a role; roles combine with '+' (a corner: 'face_s+face_e')."""
    out: dict[str, list[Claim]] = {d: [] for d in DIRS}
    for part in role.split("+"):
        if part not in ROLES:
            raise ValueError(f'unknown height role "{part}" (known: {", ".join(sorted(ROLES))})')
        for d, c in ROLES[part].items():
            out[d].append(c)
    return out


# -- the grid the solver works on ---------------------------------------------------------


@dataclass
class Grid:
    """Per tile, row-major: its role (None: unknown, a blocked tile the solver infers) and
    whether the player can be on it (walkable, surfable or a ledge)."""

    w: int
    h: int
    roles: list[str | None]
    walk: list[bool]
    sources: list[str] = field(default_factory=list)  # where each role came from (RoleTable)
    blocks: list[list[int]] = field(default_factory=list)  # tile indices grouped by formation
    formation: P.Formation = field(default_factory=P.Formation)
    # The pattern and cell within it identify matching neighbours across map seams.
    water_cells: dict[int, tuple[int, int, int]] = field(default_factory=dict)

    # Local outlines stop at a map edge. The joined solve checks what actually
    # continues beyond it before applying an outward lip.
    wet_border: set[int] = field(default_factory=set)
    water: Callable[[int, int], bool] | None = None  # RoleTable.water
    # The bridges over the ground the grid describes: it is that of the map without them.
    overpasses: list[OV.Overpass] = field(default_factory=list)

    def water_join(self, a: int, other: "Grid", b: int, d: str) -> bool:
        if a not in self.water_cells:
            return False
        pattern, x, y = self.water_cells[a]
        dx, dy = VEC[d]
        return other.water_cells.get(b) == (pattern, x + dx, y + dy)

    def at(self, x: int, y: int) -> int:
        return y * self.w + x

    @staticmethod
    def from_rows(rows: list[str], legend: dict[str, tuple[str | None, bool]]) -> "Grid":
        """A grid drawn in characters, for tests: legend maps a character to (role, walkable)."""
        h, w = len(rows), len(rows[0])
        roles, walk = [], []
        for row in rows:
            if len(row) != w:
                raise ValueError("rows differ in length")
            for ch in row:
                r, wk = legend[ch]
                roles.append(r)
                walk.append(wk)
        return Grid(w, h, roles, walk)


@dataclass(frozen=True)
class Term:
    """Cost `weight` per half-step that h[b] - h[a] lies outside [lo, hi]."""

    a: int
    b: int
    lo: float
    hi: float
    weight: float
    kind: str


def _fits(ca: list[Claim], cb: list[Claim]) -> bool:
    """Whether a's claims about b and b's claims about a (each from its own side) can
    both hold."""
    lo = max([c.lo for c in ca] + [-c.hi for c in cb], default=-INF)
    hi = min([c.hi for c in ca] + [-c.lo for c in cb], default=INF)
    return lo <= hi


def _settle(ca: list[Claim], cb: list[Claim]) -> tuple[list[Claim], list[Claim], bool]:
    """Two tiles' claims about their shared edge, with the pairs that only look like they
    disagree sorted out. Returns the claims to keep, and whether the edge is a ridge.
     - A lip next to a corner's low side: the lip is the plateau's edge and says how the
       ground drops there; the corner's guess of level-or-a-step-down gives way.
     - Both say the other side is up (face_w then face_e; face_w then corner_in_nw, the
       top of an east face starting beside a west face): a ridge, whose top is the edge
       between them. Both say the other side is down (lip_e then lip_w): two cliff tops
       with the drop between them. Either way, when they can't both hold, those claims
       go and the two tiles prefer to be level (soft, "ridge")."""
    if not ca or not cb:
        return ca, cb, False
    ka, kb = {c.kind for c in ca}, {c.kind for c in cb}
    if "lip" in ka and "corner" in kb and not _fits(ca, cb):
        cb = [c for c in cb if c.kind != "corner"]
    if "lip" in kb and "corner" in ka and not _fits(ca, cb):
        ca = [c for c in ca if c.kind != "corner"]
    ridge = False
    for way in (_up, _down):
        ua, ub = [c for c in ca if way(c)], [c for c in cb if way(c)]
        if ua and ub and not _fits(ua, ub):
            ca = [c for c in ca if not way(c)]
            cb = [c for c in cb if not way(c)]
            ridge = True
    return ca, cb, ridge


def _continues(ledge: dict[str, list[Claim]], face: dict[str, list[Claim]]) -> bool:
    """Whether one tile is a ledge that drops the way the other's face looks: beside each
    other, the ledge carries the cliff on."""
    return any(
        any(c.kind == "ledge" for c in ledge[d]) and any(c.kind in ("face", "side") for c in face[OPP[d]]) for d in DIRS
    )


def _up(c: Claim) -> bool:
    """The claim says the neighbour is level or higher, and may be higher."""
    return c.lo >= 0 and c.hi > 0


def _down(c: Claim) -> bool:
    """The claim says the neighbour is level or lower, and may be lower."""
    return c.hi <= 0 and c.lo < 0


def _unclaimed(
    ca: dict[str, list[Claim]] | None, cb: dict[str, list[Claim]] | None
) -> list[tuple[float, float, str, str]]:
    """What holds between two tiles a and b (their claims; None: unknown) when neither says
    anything of the edge they share: the range of h[b] - h[a], the term's kind and its cost."""
    if ca is None or cb is None:  # an unknown tile: as smooth as it can be
        terms = [(0, 0, "smooth", "smooth")]
        if ca is None and cb is None:
            terms.append((-1, 1, "smooth.hidden", "smooth.hidden"))  # a full step between two unknowns
        return [*terms, (-2, 2, "smooth.max", "hard")]
    # a face tile stands at the foot of its rise, a ledge tile at its lip
    if _continues(ca, cb):
        return [(-2, 0, "ledge.beside", "hard")]
    if _continues(cb, ca):
        return [(0, 2, "ledge.beside", "hard")]
    return [(0, 0, "flat", "hard")]


def edge_terms(
    ca_all: dict[str, list[Claim]] | None,
    cb_all: dict[str, list[Claim]] | None,
    walk_a: bool,
    walk_b: bool,
    a: int,
    b: int,
    d: str,
) -> list[Term]:
    """The terms on the edge between tile a and tile b, b lying `d` (E or S) of a, from the
    two tiles' claims (role_claims; None: unknown) and whether the player can be on them.
    Seams between maps use this too, so a face on one map rises onto the next."""
    terms: list[Term] = []
    mult = WALK_FACTOR ** (walk_a + walk_b)

    def add(lo, hi, kind, cost_key=None):
        terms.append(Term(a, b, lo, hi, COST[cost_key or kind] * mult, kind))

    def claim(c: Claim, flip: bool):
        # a claim from b about a is about h[a] - h[b]: flip it onto h[b] - h[a]
        lo, hi, pref = (-c.hi, -c.lo, -c.prefer) if flip else (c.lo, c.hi, c.prefer)
        add(lo, hi, c.kind, "hard")
        if c.soft_hi is not None:
            add(*((-c.soft_hi, -c.lo) if flip else (c.lo, c.soft_hi)), c.kind + ".steep")
        if lo != hi:
            add(pref, pref, c.kind + ".prefer")

    ca = ca_all[d] if ca_all is not None else []
    cb = cb_all[OPP[d]] if cb_all is not None else []
    ca, cb, ridge = _settle(ca, cb)
    if ridge:
        add(0, 0, "ridge")
    strong = [(c, False) for c in ca] + [(c, True) for c in cb]
    if strong:
        for c, flip in strong:
            claim(c, flip)
    elif ridge:
        pass  # the ridge term is the edge's only one
    else:
        for lo, hi, kind, cost_key in _unclaimed(ca_all, cb_all):
            add(lo, hi, kind, cost_key)
    return terms


def grid_claims(g: Grid) -> list[dict[str, list[Claim]] | None]:
    return [role_claims(r) if r is not None else None for r in g.roles]


def build_terms(g: Grid) -> list[Term]:
    claims = grid_claims(g)
    terms: list[Term] = []
    for y in range(g.h):
        for x in range(g.w):
            a = g.at(x, y)
            for d in (E, S):  # each edge once
                dx, dy = VEC[d]
                bx, by = x + dx, y + dy
                if bx >= g.w or by >= g.h:
                    continue
                b = g.at(bx, by)
                # Detection guarantees that a formation's external cardinal
                # neighbours are water. A generic lip can grow arbitrarily tall
                # to satisfy a distant seam, leaving the shelf above its sea.
                if g.sources and (g.sources[a] == "rock") != (g.sources[b] == "rock"):
                    drop = -2 if g.sources[a] == "rock" else 2
                    terms.append(Term(a, b, drop, drop, COST["hard"], "rock.shore"))
                elif g.sources and g.sources[a] == g.sources[b] == "rock":
                    # Separate outlines can touch without a water tile between
                    # them. Keep their base levels tied even on the last row
                    # of a connected map. Only an enclosed outline rises again.
                    step = 2 * (g.formation.tiers[bx, by] - g.formation.tiers[x, y])
                    terms.append(Term(a, b, step, step, COST["hard"], "rock.tier"))
                elif g.water_join(a, g, b, d):
                    terms.append(Term(a, b, 0, 0, COST["water.level"], "water.level"))
                else:
                    terms += edge_terms(claims[a], claims[b], g.walk[a], g.walk[b], a, b, d)
    terms += ledge_level_terms(g)
    terms += pattern_level_terms(g)
    terms += deck_level_terms(g)
    return terms


def deck_level_terms(g: Grid) -> list[Term]:
    """A bridge is level, so the ground it is walked onto from is as high at all its ends."""
    terms = []
    for bridge in g.overpasses:
        ends = [g.at(x, y) for x, y in bridge.ends]
        for b in ends[1:]:
            weight = COST["deck.level"] * WALK_FACTOR ** (g.walk[ends[0]] + g.walk[b])
            terms.append(Term(ends[0], b, 0, 0, weight, "deck.level"))
    return terms


def pattern_level_terms(g: Grid) -> list[Term]:
    """The water surrounding a formation is level. The tiles
    around it, diagonals too, that make no claims (flat ground, water, unknown) and belong to
    no other block are tied to one another. Otherwise a row of rocks could cut the sea
    in two, and each part could float to its own level."""
    terms = []
    in_blocks = {i for b in g.blocks for i in b}  # another rock beside this one isn't its ground
    for block in g.blocks:
        inside = set(block)
        ring = sorted(
            {
                g.at(x + dx, y + dy)
                for i in block
                for x, y in [(i % g.w, i // g.w)]
                for dy in (-1, 0, 1)
                for dx in (-1, 0, 1)
                if 0 <= x + dx < g.w and 0 <= y + dy < g.h
            }
            - inside
        )
        ring = [
            i for i in ring if i not in in_blocks and (g.roles[i] is None or not any(role_claims(g.roles[i]).values()))
        ]
        for b in ring[1:]:
            a = ring[0]
            terms.append(
                Term(a, b, 0, 0, COST["pattern.level"] * WALK_FACTOR ** (g.walk[a] + g.walk[b]), "pattern.level")
            )
    return terms


def _ledge_dirs(role: str | None) -> set[str]:
    """The directions a role's ledges drop toward (ledge_s+ledge_w: S and W)."""
    return {d.upper() for d in RO.directions(role, "ledge")}


def ledge_level_terms(g: Grid) -> list[Term]:
    """The ground below one connected ledge is level. Ledge tiles that touch and share a
    drop direction make one ledge (a corner piece, ledge_s+ledge_e, joins its two runs);
    the tiles it drops onto, its feet, are tied level one after the next where they
    touch each other (diagonally too, as they do around a corner). Feet that don't touch
    aren't tied: in a staircase (Route 112) a run turns a corner onto a terrace that the
    next column of the same ledge drops from again. Feet with roles are mostly level
    already (two flats beside each other are); this ties the trees and water among them,
    and makes a ledge drop half a step all along or nowhere. A tile that makes a claim of
    its own about the ledge (the lip of a rock the ledge runs into) isn't a foot."""
    n = g.w * g.h
    dirs = [_ledge_dirs(r) for r in g.roles]
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for y in range(g.h):
        for x in range(g.w):
            a = g.at(x, y)
            if not dirs[a]:
                continue
            for bx, by in ((x + 1, y), (x, y + 1)):
                if bx < g.w and by < g.h and dirs[a] & dirs[g.at(bx, by)]:
                    parent[find(a)] = find(g.at(bx, by))

    def beside(i, d):
        x, y = i % g.w + VEC[d][0], i // g.w + VEC[d][1]
        return g.at(x, y) if 0 <= x < g.w and 0 <= y < g.h else None

    feet: dict[int, set[int]] = {}
    for i in range(n):
        for d in dirs[i]:
            f = beside(i, d)
            if f is None or dirs[f] or (g.roles[f] and role_claims(g.roles[f])[OPP[d]]):
                continue
            feet.setdefault(find(i), set()).add(f)
    terms = []
    for group in feet.values():
        # tie each foot to the feet it touches, once per pair
        for a in sorted(group):
            ax, ay = a % g.w, a // g.w
            for bx, by in ((ax + 1, ay), (ax - 1, ay + 1), (ax, ay + 1), (ax + 1, ay + 1)):
                if 0 <= bx < g.w and by < g.h and g.at(bx, by) in group:
                    b = g.at(bx, by)
                    terms.append(
                        Term(a, b, 0, 0, COST["ledge.level"] * WALK_FACTOR ** (g.walk[a] + g.walk[b]), "ledge.level")
                    )
    return terms


# -- solving ---------------------------------------------------------------------------------


@dataclass
class Bend:
    kind: str
    a: tuple[int, int]
    b: tuple[int, int]
    diff: int  # h(b) - h(a), half-steps
    off: int  # half-steps outside the term's range
    cost: float

    def __str__(self) -> str:
        return f"{self.kind:14} {self.a} -> {self.b}: diff {self.diff:+d}, off by {self.off} (cost {self.cost:g})"


@dataclass
class Result:
    grid: Grid
    heights: list[int]  # half-steps, row-major
    bends: list[Bend] = field(default_factory=list)
    cost: float = 0.0

    def height(self, x: int, y: int) -> int:
        return self.heights[self.grid.at(x, y)]

    def rows(self) -> list[str]:
        """The heights as text, one character per tile (0-9, then a-z)."""
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"
        return ["".join(digits[min(self.height(x, y), 35)] for x in range(self.grid.w)) for y in range(self.grid.h)]


# A folder that keeps every solution (export.py sets it): solving takes nearly all of an export,
# and an edit to the roles or patterns changes the terms of only a few maps.
SOLUTIONS: Path | None = None
KEEP_DAYS = 14  # how long a solution nothing asked for stays there


def solve_terms(n: int, terms: list[Term]) -> list[int]:
    """Whole half-step heights for n tiles that cost the least under `terms`: from SOLUTIONS
    when this very problem was solved before, by this code and this scipy."""
    if SOLUTIONS is None:
        return _solve_terms(n, terms)
    import scipy

    problem = [(t.a, t.b, t.lo, t.hi, t.weight) for t in terms]
    key = repr((scipy.__version__, inspect.getsource(_solve_terms), EPSILON, n, problem))
    file = SOLUTIONS / f"{hashlib.sha256(key.encode()).hexdigest()}.json"
    if file.exists():
        file.touch()  # still in use (drop_old_solutions)
        return json.loads(file.read_text())
    heights = _solve_terms(n, terms)
    SOLUTIONS.mkdir(parents=True, exist_ok=True)
    part = file.with_suffix(f".{os.getpid()}")
    part.write_text(json.dumps(heights))
    part.replace(file)
    return heights


def drop_old_solutions() -> None:
    for file in SOLUTIONS.glob("*.json") if SOLUTIONS else ():
        if time.time() - file.stat().st_mtime > KEEP_DAYS * 86400:
            file.unlink(missing_ok=True)


def _solve_terms(n: int, terms: list[Term]) -> list[int]:
    try:
        from scipy.optimize import linprog
        from scipy.sparse import coo_matrix
    except ImportError as e:  # pragma: no cover
        raise SystemExit("the height solver needs scipy: pip install scipy") from e

    rows, cols, vals, rhs = [], [], [], []
    cost = [EPSILON] * n

    def slack(weight: float) -> int:
        cost.append(weight)
        return len(cost) - 1

    for t in terms:
        if t.hi < INF:  # h[b] - h[a] - s <= hi
            s, r = slack(t.weight), len(rhs)
            rows += [r, r, r]
            cols += [t.b, t.a, s]
            vals += [1, -1, -1]
            rhs.append(t.hi)
        if t.lo > -INF:  # h[a] - h[b] - s <= -lo
            s, r = slack(t.weight), len(rhs)
            rows += [r, r, r]
            cols += [t.a, t.b, s]
            vals += [1, -1, -1]
            rhs.append(-t.lo)
    a_ub = coo_matrix((vals, (rows, cols)), shape=(len(rhs), len(cost))).tocsr()
    # simplex, so the answer is a vertex: with difference constraints that's whole half-steps
    res = linprog(cost, A_ub=a_ub, b_ub=rhs, bounds=(0, None), method="highs-ds")
    if res.status != 0:
        raise RuntimeError(f"height solve failed: {res.message}")
    assert all(abs(v - round(v)) < 1e-6 for v in res.x[:n]), "solver returned fractional heights"
    return [round(v) for v in res.x[:n]]


def _result(g: Grid, terms: list[Term], heights: list[int]) -> Result:
    out = Result(g, heights)
    xy = lambda i: (i % g.w, i // g.w)  # noqa: E731
    for t in terms:
        d = heights[t.b] - heights[t.a]
        off = max(t.lo - d, d - t.hi, 0)
        if off:
            out.cost += off * t.weight
            if t.kind not in ("smooth", "corner.prefer"):
                out.bends.append(Bend(t.kind, xy(t.a), xy(t.b), d, int(off), off * t.weight))
    out.bends.sort(key=lambda b: -b.cost)
    return out


def solve(g: Grid) -> Result:
    terms = build_terms(g)
    return _result(g, terms, solve_terms(g.w * g.h, terms))


@dataclass(frozen=True)
class Seam:
    """Two maps that touch: tile (ax, ay) of grids[a] has tile (bx, by) of grids[b] on its
    side `d` (E or S)."""

    a: int
    ax: int
    ay: int
    b: int
    bx: int
    by: int
    d: str


def seam_terms(grids: list[Grid], seams: list[Seam]) -> list[tuple[Seam, Term]]:
    """The terms on each seam edge, the same as an edge inside a map would get. A term's a
    and b are tile indices within grids[seam.a] and grids[seam.b]."""
    claims = [grid_claims(g) for g in grids]
    out = []
    for s in seams:
        ga, gb = grids[s.a], grids[s.b]
        ia, ib = ga.at(s.ax, s.ay), gb.at(s.bx, s.by)
        if ga.water_join(ia, gb, ib, s.d):
            # Do not let a single prop dictate the shift of a whole coastline.
            out.append((s, Term(ia, ib, 0, 0, COST["hard"], "water.level")))
            continue
        if ga.sources and gb.sources and ga.sources[ia] == gb.sources[ib] == "rock":
            step = 2 * (gb.formation.tiers.get((s.bx, s.by), 0) - ga.formation.tiers.get((s.ax, s.ay), 0))
            out.append((s, Term(ia, ib, step, step, COST["hard"], "rock.seam")))
            continue
        ca, cb = claims[s.a][ia], claims[s.b][ib]
        if ga.sources and ga.sources[ia] == "rock" and ib not in gb.wet_border:
            ca = role_claims("flat")
        if gb.sources and gb.sources[ib] == "rock" and ia not in ga.wet_border:
            cb = role_claims("flat")
        for t in edge_terms(ca, cb, ga.walk[ia], gb.walk[ib], ia, ib, s.d):
            out.append((s, t))
    return out


SEAM_CAP = COST["hard"] / 2  # solve_joined: the most a seam term costs while a map reshapes to fit


def _pair_shift(results: list[Result], terms: list[tuple[Seam, Term]]) -> int:
    """The whole number of half-steps to add to the second map's heights (as seen from the
    first) that bends `terms`, all on one pair's seams, least; the smallest such, by size."""
    diffs = [(results[s.b].heights[t.b] - results[s.a].heights[t.a], t) for s, t in terms]
    candidates = {0} | {int(v) for d, t in diffs for v in (t.lo - d, t.hi - d) if abs(v) < INF}

    def cost(k):
        return sum(max(t.lo - d - k, d + k - t.hi, 0) * t.weight for d, t in diffs)

    return min(candidates, key=lambda k: (cost(k), abs(k)))


def solve_joined(
    grids: list[Grid], seams: list[Seam], sweeps: int = 2
) -> tuple[list[Result], dict[tuple[int, int], int], list[tuple[Seam, Bend]]]:
    """Solve maps that touch so their heights agree where they meet. They needn't share one
    scale: the player only ever sees a map and its neighbours, so each map keeps its own
    heights and each pair of neighbours a shift, the half-steps to add to the second map's
    heights to see them from the first. Maps that form a loop whose heights don't add up
    (Littleroot, Oldale, Petalburg and the routes between) are then no trouble.
     1. each map is solved on its own;
     2. each pair of neighbours gets the shift that bends the terms on its seam edges (the
        same terms an edge inside a map gets) least;
     3. `sweeps` times, each map is solved again with its neighbours' tiles across its seams
        held where they are (shifted into its scale), so it can reshape to fit them (a
        ledge drops nothing, unknown ground rises), and its pairs' shifts are found again.
        Seam terms cost at most SEAM_CAP here, less than any hard term inside a map: a map
        gives way only where that's cheap, so a neighbour that's wrong (badly classified)
        doesn't bend it.
    Each map ends with its lowest tile at 0. Returns each map's result, the shifts by
    (seam.a, seam.b), and the bent seam terms, each with its seam."""
    own = [build_terms(g) for g in grids]
    results = [_result(g, own[i], solve_terms(g.w * g.h, own[i])) for i, g in enumerate(grids)]
    terms = seam_terms(grids, seams)
    by_pair: dict[tuple[int, int], list[tuple[Seam, Term]]] = {}
    for s, t in terms:
        by_pair.setdefault((s.a, s.b), []).append((s, t))
    shift = {pair: _pair_shift(results, ts) for pair, ts in by_pair.items()}

    def shift_of(i: int, j: int) -> int:  # add to j's heights to see them from i
        return shift[(i, j)] if (i, j) in shift else -shift[(j, i)]

    for _ in range(sweeps if seams else 0):
        for i, g in enumerate(grids):
            n = g.w * g.h
            ref, extra, local = n, {}, list(own[i])
            for s, t in terms:
                # A footprint crossing the seam is as rigid as one within a map.
                weight = COST["water.level"] if t.kind == "water.level" else min(t.weight, SEAM_CAP)
                if s.a == i == s.b:
                    continue
                if s.a == i:
                    v = extra.setdefault((s.b, t.b), n + 1 + len(extra))
                    local.append(Term(t.a, v, t.lo, t.hi, weight, t.kind))
                elif s.b == i:
                    v = extra.setdefault((s.a, t.a), n + 1 + len(extra))
                    local.append(Term(v, t.b, t.lo, t.hi, weight, t.kind))
            if not extra:
                continue
            for (j, tile), v in extra.items():  # hold the neighbours' tiles: h[v] - h[ref] = their height
                hj = results[j].heights[tile] + shift_of(i, j)
                local.append(Term(ref, v, hj, hj, COST["hard"] * 1000, "pin"))
            hs = solve_terms(n + 1 + len(extra), local)
            results[i] = _result(g, own[i], [h - hs[ref] for h in hs[:n]])
            for pair, ts in by_pair.items():
                if i in pair:
                    shift[pair] = _pair_shift(results, ts)
    for r in results:
        low = min(r.heights, default=0)
        r.heights = [h - low for h in r.heights]
    shift = {pair: _pair_shift(results, ts) for pair, ts in by_pair.items()}
    bends = []
    for s, t in terms:
        d = results[s.b].heights[t.b] + shift[(s.a, s.b)] - results[s.a].heights[t.a]
        off = max(t.lo - d, d - t.hi, 0)
        if off and t.kind not in ("smooth", "corner.prefer"):
            bends.append((s, Bend(t.kind, (s.ax, s.ay), (s.bx, s.by), d, int(off), off * t.weight)))
    bends.sort(key=lambda sb: -sb[1].cost)
    return results, shift, bends


# -- from a ROM map -------------------------------------------------------------------------

ROLES_JSON = Path(__file__).resolve().parent / "roles_bpee.json"

# The role a behavior's class (the game's tiles_<game>.json, docs/game-data.md) gives its
# tiles when the role table says nothing more specific. The same for every game.
CLASS_ROLES = {
    **{f"ledge_{d}": f"ledge_{d}" for d in "nesw"},
    **{f"ledge_{a}{b}": f"ledge_{a}+ledge_{b}" for a, b in ("se", "sw", "ne", "nw")},
    "waterfall": "face_s",
}


class RoleTable:
    """Which role a metatile has, most specific first: a map's tile override, a map's
    metatile override, a rock standing in the sea (rock pieces with water all round them,
    including enclosed ridges), the tileset's entry, the behavior's (the table's own
    "behaviors", then the role of the
    behavior's class in the game's tile table: a ledge, a waterfall), then by collision
    (walkable: flat, surfable: water, blocked: unknown)."""

    def __init__(self, path: Path = ROLES_JSON):
        self.path = Path(path)
        d = self.raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.tilesets = {ts: {int(k, 16): v for k, v in t.items()} for ts, t in d.get("tilesets", {}).items()}
        self.behaviors: dict[str, str] = d.get("behaviors", {})
        self.maps = d.get("maps", {})
        import rom as R

        self.water_parts = {}
        self.wet_tiles = {}
        objects = self.objects = ObjectTable()
        if d.get("water_objects"):
            # A prop in the shallows is still water around a neighbouring
            # formation. Its own placement and collision remain independent.
            self.wet_tiles = {
                ts: {mid for mid, obj in tiles.items() if objects.types[obj].get("ground") in ("water", "shallow")}
                for ts, tiles in objects.tiles.items()
            }
            for index, pattern in enumerate(objects.patterns):
                if objects.types[pattern["type"]].get("ground") != "water" or not pattern.get("part", True):
                    continue  # or another object's own metatiles, which stand on land on other maps
                for y, row in enumerate(P.parse_rows(pattern["rows"])):
                    for x, cell in enumerate(row):
                        for mid in cell:
                            ts = pattern["primary" if mid < R.METATILES_IN_PRIMARY else "secondary"]
                            parts = self.water_parts.setdefault(ts, {})
                            if mid in parts:
                                raise ValueError(f"ambiguous water object cell {mid:#x}")
                            parts[mid] = (index, x, y)
        # rocks standing in the sea, any size, for patterns.rocks(): (pieces, water ids, water
        # behaviours, the outline roles of pieces without a tileset role)
        self.rock_tops = P.parse_ids(d.get("rock_tops", {}))
        self.rocks = [
            (
                P.parse_ids(r["pieces"]),
                P.parse_ids(r.get("water", {})),
                r.get("water_behaviors", []),
                {ts: {int(k, 16): v for k, v in t.items()} for ts, t in r.get("roles", {}).items()},
            )
            for r in d.get("rocks", [])
        ]
        for role in self._all_roles():
            if role:  # "" is unknown
                role_claims(RO.over(role, wet=False))  # fail early on a typo

    def _all_roles(self):
        yield from self.behaviors.values()
        for t in self.tilesets.values():
            yield from t.values()
        for m in self.maps.values():
            yield from m.get("metatiles", {}).values()
            yield from m.get("tiles", {}).values()
        for *_, outline in self.rocks:
            for t in outline.values():
                yield from t.values()

    # where a tile's role came from, most specific first (Grid.sources)
    SOURCES = ("tile", "map", "rock", "tileset", "behavior", "walkable", "surfable", "blocked")

    def water(self, maps, m):
        """is_water(x, y) for a map, the one meaning of water for everything that asks what a
        rock or a coast stands in: the sea and the shallows by behaviour, the ids the rocks'
        entries list as water, and the objects standing in water."""
        behaviors = {name for _, _, names, _ in self.rocks for name in names}
        by_behavior = P.sea(maps, m, behaviors)
        tileset = P.tileset_of(maps, m)
        listed = [self.wet_tiles, self.water_parts, *(ids for _, ids, _, _ in self.rocks)]

        def wet(x, y):
            mid = m.metatile(x, y)
            return any(mid in ids.get(tileset(mid), ()) for ids in listed) or by_behavior(x, y)

        return wet

    def joined_grids(self, maps, layouts, edges):
        overpasses = [OV.find(maps, m, self.objects) for m in layouts]
        layouts = [OV.laid_open(m, bridges) for m, bridges in zip(layouts, overpasses)]
        forms = [P.Formation() for _ in layouts]
        tilesets = [P.tileset_of(maps, m) for m in layouts]
        waters = [self.water(maps, m) for m in layouts]
        for pieces, _, _, outline in self.rocks:
            outlines, excluded = {}, set()
            for i, m in enumerate(layouts):
                overrides = self.maps.get(m.name, {})
                mids = {int(k, 16) for k in overrides.get("metatiles", {})}
                for y in range(m.height):
                    for x in range(m.width):
                        mid = m.metatile(x, y)
                        ts = tilesets[i](mid)
                        if mid not in pieces.get(ts, ()):
                            continue
                        role = outline.get(ts, {}).get(mid, self.tilesets.get(ts, {}).get(mid))
                        outlines[i, x, y] = P.open_sides(role)
                        if mid in mids or f"{x},{y}" in overrides.get("tiles", {}):
                            excluded.add((i, x, y))

            def wet(t):
                i, x, y = t
                return waters[i](x, y)

            for dest, src in zip(forms, P.formations(edges, outlines, wet, excluded)):
                dest.roles.update(src.roles)
                dest.tiers.update(src.tiers)
                dest.cuts.update(src.cuts)
                for group in src.groups.values():
                    dest.groups[len(dest.groups)] = group
        grids = [self._grid(maps, m, f) for m, f in zip(layouts, forms)]
        for g, bridges in zip(grids, overpasses):
            g.overpasses = bridges
        return grids

    def grid(self, maps, m) -> Grid:
        return self.joined_grids(maps, [m], P.MapEdges([(m.width, m.height)], []))[0]

    def _grid(self, maps, m, formation) -> Grid:
        """The solver's grid for a StaticMap read by tools/mapviewer/rom.py (or decomp.py),
        with each tile's role source in Grid.sources."""
        import rom as R

        primary = self.tilesets.get(maps.data.tileset_name(m.primary), {})
        secondary = self.tilesets.get(maps.data.tileset_name(m.secondary), {})
        over = self.maps.get(m.name, {})
        over_meta = {int(k, 16): v for k, v in over.get("metatiles", {}).items()}
        over_tile = {tuple(int(p) for p in k.split(",")): v for k, v in over.get("tiles", {}).items()}
        tileset_of = P.tileset_of(maps, m)
        water_cells = {}
        over_rock = formation.roles
        classes = getattr(maps.data, "tile_classes", {})
        by_class = {b: CLASS_ROLES[c] for b, c in classes.items() if c in CLASS_ROLES}
        roles, walk, sources = [], [], []
        water = self.water(maps, m)

        def wet(x, y):
            return water(x, y) or maps.classify(m, x, y) == R.SURFABLE

        for y in range(m.height):
            for x in range(m.width):
                mid, cls = m.metatile(x, y), maps.classify(m, x, y)
                beh = maps.data.behavior_names.get(m.behavior(x, y), "")
                ts = primary if mid < R.METATILES_IN_PRIMARY else secondary
                if (x, y) in over_tile:
                    role, src = over_tile[(x, y)], "tile"
                elif mid in over_meta:
                    role, src = over_meta[mid], "map"
                elif (x, y) in over_rock:
                    role, src = over_rock[(x, y)], "rock"
                elif mid in ts:
                    role, src = ts[mid], "tileset"
                elif beh in self.behaviors:
                    role, src = self.behaviors[beh], "behavior"
                elif beh in by_class:
                    role, src = by_class[beh], "behavior"
                elif cls == R.SURFABLE:
                    role, src = "water", "surfable"
                elif cls == R.BLOCKED:
                    role, src = None, "blocked"
                else:
                    role, src = "flat", "walkable"
                role = RO.over(role, wet=y == 0 or wet(x, y - 1))
                cell = self.water_parts.get(tileset_of(mid), {}).get(mid)
                if cell is not None and src not in ("tile", "map"):
                    water_cells[len(roles)] = cell
                roles.append(role or None)  # "" in the table forces unknown
                sources.append(src)
                walk.append(cls != R.BLOCKED)  # ledges count: the player crosses them
        g = Grid(m.width, m.height, roles, walk)
        g.sources = sources
        g.blocks = [[g.at(*t) for t in b] for b in formation.groups.values()]
        g.formation = formation
        g.water_cells = water_cells
        g.water = water
        if self.rocks:
            border = [(x, y) for x in range(m.width) for y in (0, m.height - 1)]
            border += [(x, y) for y in range(1, m.height - 1) for x in (0, m.width - 1)]
            g.wet_border = {g.at(x, y) for x, y in border if g.water(x, y)}
        return g


def main() -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mapviewer"))
    import fake_rom
    import rom as R

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", type=Path)
    ap.add_argument("--decomp", type=Path, help="a pokeemerald checkout")
    ap.add_argument("--map", required=True, help="NAME (e.g. ROUTE114), or GROUP.NUM with a ROM")
    ap.add_argument("--roles", type=Path, default=ROLES_JSON)
    args = ap.parse_args()
    if args.decomp:
        import decomp

        maps = decomp.DecompMaps(args.decomp)
        name = args.map.upper().removeprefix("MAP_")
        if name not in maps.list():
            print(f'no map "{name}" in {args.decomp}', file=sys.stderr)
            return 1
        m = maps.read(name)
    else:
        maps = R.RomMaps(args.rom.read_bytes() if args.rom else fake_rom.build())
        hit = [(g, n) for g, n, nm in maps.list() if nm.lower() == args.map.lower() or f"{g}.{n}" == args.map]
        if not hit:
            print(f'no map matches "{args.map}"', file=sys.stderr)
            return 1
        m = maps.read(*hit[0])
    res = solve(RoleTable(args.roles).grid(maps, m))
    print(f"{m.name}: {m.width}x{m.height}, heights in half-steps, total cost {res.cost:g}")
    print("\n".join(res.rows()))
    print(f"{len(res.bends)} bent constraints" + (":" if res.bends else ""))
    for b in res.bends:
        print("  " + str(b))
    return 0


if __name__ == "__main__":
    sys.exit(main())
