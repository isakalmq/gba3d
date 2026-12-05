"""Check a room's pieces against the game map: interaction tiles and collision.

    python3 tools/blender/interior/tilecheck.py rooms/<room>.json [--decomp DIR] [--fetch]

Reads, for the room's `map` (the decomp's map name), from a pokeemerald checkout at DIR
(default: $POKEEMERALD, else a cache in ~/.cache/gba3d/pokeemerald that --fetch fills
from GitHub):
  data/maps/<Map>/map.json             bg_events (signs, PCs, books...), object_events,
                                       coord_events and warps, each on an x, y tile
  data/layouts/layouts.json            the map's size, block data and tilesets
  data/layouts/<Layout>/map.bin        u16 per tile: metatile (bits 0-9), collision (10-11)
  data/tilesets/*/*/metatile_attributes.bin   the metatiles' behaviours (bits 0-7)
  include/constants/metatile_behaviors.h      the behaviours' names
Interactions come from both bg_events and behaviours (in Emerald the TVs, the region map,
the stairs and the rugs are behaviours, not events).

Prints, from the room as exported for the game (room.py --game) and the pieces' GLB
bounds:
  - each interaction tile with the pieces on it (a TV with no TV on its tile, or the TV
    a row off, shows here); people and item balls (object_events) are left out, as the
    game draws them;
  - floor pieces that cover walkable tiles, and blocked tiles nothing stands on.
The file formats are pokeemerald's; another game's decomp needs its own reader here.
Run from the repository root.
"""
import argparse
import json
import math
import os
import re
import struct
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
REPO = "https://raw.githubusercontent.com/pret/pokeemerald/master"
# behaviours that don't call for a piece on that tile: plain floor, and the floor where a
# secret base's decorations may stand (the bedrooms' rugs)
PLAIN = {"MB_NORMAL", "MB_HOLDS_SMALL_DECORATION", "MB_HOLDS_LARGE_DECORATION"}
OVERHANG = 0.2      # a piece may reach this far into a neighbouring tile without covering it

ap = argparse.ArgumentParser()
ap.add_argument("room")
ap.add_argument("--decomp", default=os.environ.get("POKEEMERALD",
                                                    os.path.expanduser("~/.cache/gba3d/pokeemerald")))
ap.add_argument("--fetch", action="store_true", help="download missing decomp files from GitHub")
A = ap.parse_args()


def path(rel):
    p = os.path.join(A.decomp, rel)
    if not os.path.exists(p):
        if not A.fetch:
            raise SystemExit(f"missing {p} (pass --fetch to download it, or --decomp a checkout)")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        urllib.request.urlretrieve(f"{REPO}/{rel}", p)
    return p


def u16s(rel):
    b = open(path(rel), "rb").read()
    return struct.unpack("<%dH" % (len(b) // 2), b)


def tileset_dir(sym):        # gTileset_BrendansMaysHouse -> brendans_mays_house
    return re.sub(r"(?<!^)(?=[A-Z])", "_", sym.removeprefix("gTileset_")).lower()


R = json.load(open(A.room))
M = json.load(open(path(f"data/maps/{R['map']}/map.json")))
L = next(l for l in json.load(open(path("data/layouts/layouts.json")))["layouts"] if l.get("id") == M["layout"])
W, H = L["width"], L["height"]
blocks = u16s(L["blockdata_filepath"])
prim = u16s(f"data/tilesets/primary/{tileset_dir(L['primary_tileset'])}/metatile_attributes.bin")
sec = u16s(f"data/tilesets/secondary/{tileset_dir(L['secondary_tileset'])}/metatile_attributes.bin")
names = re.findall(r"^\s+(MB_\w+)", open(path("include/constants/metatile_behaviors.h")).read(), re.M)


def behaviour(mt):
    a = prim[mt] if mt < 512 else sec[mt - 512] if mt - 512 < len(sec) else 0
    b = a & 0xFF
    return names[b] if b < len(names) else hex(b)


blocked = {(c, r) for r in range(H) for c in range(W) if (blocks[r * W + c] >> 10) & 3}
events = {}                              # tile -> what the game does there
for e in M.get("bg_events") or []:
    events.setdefault((e["x"], e["y"]), []).append(f"bg {e.get('script', e.get('type'))}")
for e in M.get("coord_events") or []:
    events.setdefault((e["x"], e["y"]), []).append(f"step {e.get('script')} (a trigger; nothing to model)")
for e in M.get("warp_events") or []:
    events.setdefault((e["x"], e["y"]), []).append(f"warp {e.get('dest_map')}")
# object_events (people, item balls) are drawn by the game itself, not modelled here
for r in range(H):
    for c in range(W):
        b = behaviour(blocks[r * W + c] & 0x3FF)
        if b not in PLAIN:
            events.setdefault((c, r), []).append(b)


def bounds(name):
    d = open(os.path.join(ROOT, "godot/assets/interior", f"{name}.glb"), "rb").read()
    jl = struct.unpack_from("<I", d, 12)[0]
    j = json.loads(d[20:20 + jl])
    lo, hi = [1e9] * 3, [-1e9] * 3
    for nd in j["nodes"]:
        if "mesh" not in nd:
            continue
        t, sc = nd.get("translation", [0, 0, 0]), nd.get("scale", [1, 1, 1])
        for p in j["meshes"][nd["mesh"]]["primitives"]:
            a = j["accessors"][p["attributes"]["POSITION"]]
            mn = [a["min"][i] * sc[i] + t[i] for i in range(3)]
            mx = [a["max"][i] * sc[i] + t[i] for i in range(3)]
            lo = [min(x, y, z) for x, y, z in zip(lo, mn, mx)]
            hi = [max(x, y, z) for x, y, z in zip(hi, mn, mx)]
    return (lo[0], -hi[2]), (hi[0], -lo[2]), lo[1]   # glTF (x, y up, z) -> Blender (x, -z, y); bottom


def tiles_of(p):
    """The tiles a placed piece covers (by more than OVERHANG, or by half of a thin piece's
    own size), and its centre (column, row) in tile units."""
    (x0, y0), (x1, y1), _ = bounds(p["name"])
    s, t = p.get("scale", 1.0), math.radians(p["yaw"])
    pts = [(x * s, y * s) for x in (x0, x1) for y in (y0, y1)]
    pts = [(x * math.cos(t) - y * math.sin(t), x * math.sin(t) + y * math.cos(t)) for x, y in pts]
    X, Z = p["position"][0], p["position"][2]            # Godot z = the map's row direction
    xs, zs = [X + x for x, _ in pts], [Z - y for _, y in pts]
    need_x, need_z = min(OVERHANG, (max(xs) - min(xs)) / 2), min(OVERHANG, (max(zs) - min(zs)) / 2)
    out = set()
    for c in range(math.floor(min(xs)), math.ceil(max(xs))):
        for r in range(math.floor(min(zs)), math.ceil(max(zs))):
            ox = min(max(xs), c + 1) - max(min(xs), c)
            oz = min(max(zs), r + 1) - max(min(zs), r)
            if ox > need_x - 1e-6 and oz > need_z - 1e-6 and 0 <= c < W and 0 <= r < H:
                out.add((c, r))
    return out, ((min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2), (min(xs), max(xs), min(zs), max(zs))


G = json.load(open(os.path.join(ROOT, "godot/assets/interior/rooms", f"{R['game_map']}.json")))
pieces = [(p, *tiles_of(p)) for p in G["pieces"] if not p["name"].endswith("_shell")]


def gap(box, t):
    """How far a piece's footprint is from tile t (0 if they touch)."""
    x0, x1, z0, z1 = box
    return math.hypot(max(t[0] - x1, x0 - t[0] - 1, 0), max(t[1] - z1, z0 - t[1] - 1, 0))

print(f"{R['map']}: {W} x {H}")
print("\nInteraction tiles (the piece that shows each must stand on it):")
for t in sorted(events, key=lambda t: (t[1], t[0])):
    on = [f"{p['name']} (centre {cx:.2f}, {cz:.2f})" for p, tl, (cx, cz), _ in pieces if t in tl]
    state = "blocked" if t in blocked else "walkable"
    print(f"  {t} {state:8s} {'; '.join(events[t])}")
    if on:
        print(f"      on it: {', '.join(on)}")
    elif all("nothing to model" in e for e in events[t]):
        continue
    else:
        near = sorted((gap(box, t), p["name"]) for p, _, _, box in pieces if gap(box, t) < 0.5)
        print("      on it: -- nothing --" + (f" (nearest: {near[0][1]}, {near[0][0]:.2f} away)" if near else ""))

print("\nFloor pieces on walkable tiles (fine for rugs, mats and chairs):")
covered = set()
for p, tl, _, _ in pieces:
    covered |= tl
    if p["position"][1] + bounds(p["name"])[2] * p.get("scale", 1.0) > 0.3:   # on a desk, a shelf or a wall
        continue
    walk = sorted(t for t in tl if t not in blocked)
    if walk:
        print(f"  {p['name']} at ({p['position'][0]:.2f}, {p['position'][2]:.2f}): {walk}")
print("\nBlocked floor tiles with nothing on them:",
      sorted((t for t in blocked if t not in covered and t[1] >= 2), key=lambda t: (t[1], t[0])) or "none")
