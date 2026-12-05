"""Which tiles each floor piece of a room covers, against the map's collision.

    python3 tools/blender/interior/tilecheck.py <rooms/room.json> <map.bin> <map width>

<map.bin> is the decomp's data/layouts/<Layout>/map.bin (u16 per tile, collision in bits
10-11). Reads the room as exported for the game (room.py --game) and the pieces' GLB bounds.
Prints each floor piece's tiles, flags those that cover walkable tiles, and lists blocked
tiles nothing stands on. Run from the repository root.
"""
import json, math, struct, sys
room, col_bin, W = sys.argv[1], sys.argv[2], int(sys.argv[3])
b = open(col_bin, "rb").read(); n = len(b) // 2
v = struct.unpack("<%dH" % n, b); H = n // W
blocked = {(c, r) for r in range(H) for c in range(W) if (v[r * W + c] >> 10) & 3}
R = json.load(open(room))
def bounds(name):
    d = open(f"godot/assets/interior/{name}.glb", "rb").read()
    jl = struct.unpack_from("<I", d, 12)[0]; j = json.loads(d[20:20 + jl])
    lo, hi = [1e9] * 3, [-1e9] * 3
    for nd in j["nodes"]:
        if "mesh" not in nd: continue
        t = nd.get("translation", [0, 0, 0]); sc = nd.get("scale", [1, 1, 1])
        for p in j["meshes"][nd["mesh"]]["primitives"]:
            a = j["accessors"][p["attributes"]["POSITION"]]
            mn = [a["min"][i] * sc[i] + t[i] for i in range(3)]; mx = [a["max"][i] * sc[i] + t[i] for i in range(3)]
            lo = [min(x, y, z) for x, y, z in zip(lo, mn, mx)]; hi = [max(x, y, z) for x, y, z in zip(hi, mn, mx)]
    # glTF (x, y up, z) -> Blender (x, -z, y)
    return (lo[0], -hi[2]), (hi[0], -lo[2])
g = json.load(open(f"godot/assets/interior/rooms/{R['game_map']}.json"))
covered = {}
for p in g["pieces"]:
    if p["name"].endswith("_shell"): continue
    (x0, y0), (x1, y1) = bounds(p["name"])
    s = p.get("scale", 1.0); t = math.radians(p["yaw"])
    pts = [(x * s, y * s) for x in (x0, x1) for y in (y0, y1)]
    pts = [(x * math.cos(t) - y * math.sin(t), x * math.sin(t) + y * math.cos(t)) for x, y in pts]
    X, Z = p["position"][0], p["position"][2]          # Godot z = map row direction
    xs = [X + x for x, _ in pts]; zs = [Z - y for _, y in pts]
    tiles = set()
    for c in range(math.floor(min(xs)), math.ceil(max(xs))):
        for r in range(math.floor(min(zs)), math.ceil(max(zs))):
            ox = min(max(xs), c + 1) - max(min(xs), c); oz = min(max(zs), r + 1) - max(min(zs), r)
            if ox > 0.15 and oz > 0.15: tiles.add((c, r))
    if p["position"][1] > 0.5: continue                  # on a desk or a shelf: not a footprint
    walk = sorted(t for t in tiles if t not in blocked)
    print(f"{p['name']:20s} at ({X:5.2f},{Z:5.2f}) covers {sorted(tiles)}" + (f"  ** on walkable {walk}" if walk else ""))
    for t in tiles: covered.setdefault(t, []).append(p["name"])
print("blocked tiles with nothing on them:", sorted(t for t in blocked if t not in covered and t[1] >= 2))
