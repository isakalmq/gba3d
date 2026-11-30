// Live collision grid from the game's map buffer, plus pathfinding. Mirrors emerald/mapgrid.py.
// Passability follows GetCollisionAtCoords / CheckForObjectEventCollision: collision bits,
// elevation, one-way walls, ledges, and the map-connection edge.
using System;
using System.Collections.Generic;
using System.Linq;

namespace Emerald.Bridge;

public readonly record struct Step(int X, int Y, Dir Direction, bool Jump = false);

public sealed class MapGrid
{
    public ushort[] Blocks { get; }     // Height x Width, buffer coords
    public byte[] Behaviors { get; }
    public int Width { get; }
    public int Height { get; }
    public int Connections { get; }     // bit0 south, bit1 north, bit2 west, bit3 east
    readonly EmeraldData _d;
    readonly Dictionary<Dir, int> _jump;
    readonly Dictionary<Dir, HashSet<int>> _blockedFrom, _blockedInto;

    public MapGrid(ushort[] blocks, byte[] behaviors, int width, int height, int connections, EmeraldData d)
    {
        Blocks = blocks; Behaviors = behaviors; Width = width; Height = height; Connections = connections; _d = d;
        var mb = d.Mb;
        _jump = new()
        {
            [Dir.South] = mb["MB_JUMP_SOUTH"], [Dir.North] = mb["MB_JUMP_NORTH"],
            [Dir.West] = mb["MB_JUMP_WEST"], [Dir.East] = mb["MB_JUMP_EAST"],
        };
        HashSet<int> Set(params string[] names) => names.Select(n => mb[n]).ToHashSet();
        var n = Set("MB_IMPASSABLE_NORTH", "MB_IMPASSABLE_NORTHEAST", "MB_IMPASSABLE_NORTHWEST", "MB_IMPASSABLE_SOUTH_AND_NORTH");
        var s = Set("MB_IMPASSABLE_SOUTH", "MB_IMPASSABLE_SOUTHEAST", "MB_IMPASSABLE_SOUTHWEST", "MB_IMPASSABLE_SOUTH_AND_NORTH");
        var e = Set("MB_IMPASSABLE_EAST", "MB_IMPASSABLE_NORTHEAST", "MB_IMPASSABLE_SOUTHEAST", "MB_IMPASSABLE_WEST_AND_EAST",
                    "MB_SECRET_BASE_BREAKABLE_DOOR");
        var w = Set("MB_IMPASSABLE_WEST", "MB_IMPASSABLE_NORTHWEST", "MB_IMPASSABLE_SOUTHWEST", "MB_IMPASSABLE_WEST_AND_EAST",
                    "MB_SECRET_BASE_BREAKABLE_DOOR");
        // gOppositeDirectionBlockedMetatileFuncs (current tile) / gDirectionBlockedMetatileFuncs (destination)
        _blockedFrom = new() { [Dir.South] = s, [Dir.North] = n, [Dir.West] = w, [Dir.East] = e };
        _blockedInto = new() { [Dir.South] = n, [Dir.North] = s, [Dir.West] = e, [Dir.East] = w };
    }

    public EmeraldData Data => _d;

    // -- cell queries (buffer coords) ------------------------------------------
    bool Inside(int bx, int by) => bx >= 0 && bx < Width && by >= 0 && by < Height;
    public ushort Block(int bx, int by) => Blocks[by * Width + bx];

    public int Collision(int bx, int by)
    {
        if (!Inside(bx, by)) return 1;
        int b = Block(bx, by);
        return b == G.GridUndefined ? 1 : (b & G.GridCollisionMask) >> 10;
    }

    public int Elevation(int bx, int by)
    {
        if (!Inside(bx, by)) return 0;
        int b = Block(bx, by);
        return b == G.GridUndefined ? 0 : b >> G.GridElevationShift;
    }

    public int BehaviorAt(int bx, int by) => Inside(bx, by) ? Behaviors[by * Width + bx] : 0;

    /// <summary>GetMapBorderIdAt != CONNECTION_INVALID.</summary>
    bool EdgeOk(int bx, int by)
    {
        if (!Inside(bx, by) || Block(bx, by) == G.GridUndefined) return false;
        int c = Connections, O = G.MapOffset;
        if (bx >= Width - (O + 1)) return (c & 8) != 0;
        if (bx < O) return (c & 4) != 0;
        if (by >= Height - O) return (c & 1) != 0;
        if (by < O) return (c & 2) != 0;
        return true;
    }

    static bool ElevMismatch(int cur, int tile) =>
        cur != G.ElevationTransition && tile != G.ElevationTransition && tile != G.ElevationMultiLevel && tile != cur;

    /// <summary>Tiles the player can reach with one input: (x, y, newElev, dir, jump, cost).</summary>
    public IEnumerable<(int x, int y, int elev, Dir dir, bool jump, int cost)> Neighbors(
        int bx, int by, int elev, bool surfing, HashSet<(int, int)> blocked)
    {
        int curBeh = BehaviorAt(bx, by);
        foreach (var dir in G.Dirs)
        {
            var (dx, dy) = G.Vec(dir);
            int tx = bx + dx, ty = by + dy;
            int beh = BehaviorAt(tx, ty);
            if (beh == _jump[dir] && !surfing)
            {
                int lx = tx + dx, ly = ty + dy;
                if (!blocked.Contains((lx, ly)) && Inside(lx, ly)) yield return (lx, ly, elev, dir, true, 2);
                continue;
            }
            if (blocked.Contains((tx, ty))) continue;
            if (Collision(tx, ty) != 0 || !EdgeOk(tx, ty)) continue;
            if (_blockedFrom[dir].Contains(curBeh) || _blockedInto[dir].Contains(beh)) continue;
            int tileElev = Elevation(tx, ty);
            // CanStopSurfing: surfing onto default-elevation land is allowed
            if (ElevMismatch(elev, tileElev) && !(surfing && tileElev == G.ElevationDefault)) continue;
            int newElev = tileElev is G.ElevationTransition or G.ElevationMultiLevel ? elev : tileElev;
            int cost = _d.Encounter.Contains(beh) ? 3 : 1;   // mild preference for avoiding grass
            yield return (tx, ty, newElev, dir, false, cost);
        }
    }

    HashSet<(int, int)> ToBuffer(IEnumerable<(int x, int y)>? tiles) =>
        (tiles ?? Enumerable.Empty<(int, int)>()).Select(t => (t.x + G.MapOffset, t.y + G.MapOffset)).ToHashSet();

    /// <summary>A* from start to goal (map coords); null if unreachable. Costs are tenths of a
    /// step and each change of direction costs a little, so the straightest short path wins.</summary>
    public List<Step>? FindPath((int x, int y) start, int elev, (int x, int y) goal, bool surfing = false,
                                IEnumerable<(int x, int y)>? blocked = null, int maxNodes = 40000)
    {
        int O = G.MapOffset;
        int sx = start.x + O, sy = start.y + O, gx = goal.x + O, gy = goal.y + O;
        var blockedB = ToBuffer(blocked);
        blockedB.Remove((sx, sy));
        if ((sx, sy) == (gx, gy)) return new List<Step>();
        int H(int x, int y) => (Math.Abs(x - gx) + Math.Abs(y - gy)) * 10;
        var startState = (sx, sy, elev, Dir.None);
        var frontier = new PriorityQueue<(int x, int y, int e, Dir d), (int f, int g)>();
        frontier.Enqueue(startState, (H(sx, sy), 0));
        var came = new Dictionary<(int, int, int, Dir), ((int, int, int, Dir) prev, Dir dir, bool jump)?> { [startState] = null };
        var cost = new Dictionary<(int, int, int, Dir), int> { [startState] = 0 };
        int expanded = 0;
        while (frontier.TryDequeue(out var state, out var pri))
        {
            var (x, y, e, last) = state;
            if ((x, y) == (gx, gy)) return Reconstruct(came, state);
            if (pri.g > cost.GetValueOrDefault(state, int.MaxValue)) continue;
            if (++expanded > maxNodes) return null;
            foreach (var (nx, ny, ne, dir, jump, c) in Neighbors(x, y, e, surfing, blockedB))
            {
                var ns = (nx, ny, ne, dir);
                int ng = pri.g + c * 10 + (last != Dir.None && dir != last ? 1 : 0);
                if (ng < cost.GetValueOrDefault(ns, int.MaxValue))
                {
                    cost[ns] = ng;
                    came[ns] = (state, dir, jump);
                    frontier.Enqueue(ns, (ng + H(nx, ny), ng));
                }
            }
        }
        return null;
    }

    static List<Step> Reconstruct(Dictionary<(int, int, int, Dir), ((int, int, int, Dir) prev, Dir dir, bool jump)?> came,
                                  (int, int, int, Dir) state)
    {
        var steps = new List<Step>();
        while (came[state] is { } link)
        {
            steps.Add(new Step(state.Item1 - G.MapOffset, state.Item2 - G.MapOffset, link.dir, link.jump));
            state = link.prev;
        }
        steps.Reverse();
        return steps;
    }

    /// <summary>All tiles (map coords) reachable from start.</summary>
    public HashSet<(int x, int y)> Reachable((int x, int y) start, int elev, bool surfing = false,
                                             IEnumerable<(int x, int y)>? blocked = null)
    {
        var blockedB = ToBuffer(blocked);
        var s = (start.x + G.MapOffset, start.y + G.MapOffset, elev);
        var seen = new HashSet<(int, int, int)> { s };
        var stack = new Stack<(int x, int y, int e)>();
        stack.Push(s);
        while (stack.Count > 0)
        {
            var (x, y, e) = stack.Pop();
            foreach (var (nx, ny, ne, _, _, _) in Neighbors(x, y, e, surfing, blockedB))
                if (seen.Add((nx, ny, ne))) stack.Push((nx, ny, ne));
        }
        return seen.Select(t => (t.Item1 - G.MapOffset, t.Item2 - G.MapOffset)).ToHashSet();
    }

    /// <summary>The reachable tile closest to target: how an approximate location is snapped.</summary>
    public (int x, int y)? NearestReachable((int x, int y) start, int elev, (int x, int y) target,
                                            bool surfing = false, IEnumerable<(int x, int y)>? blocked = null)
    {
        var tiles = Reachable(start, elev, surfing, blocked);
        if (tiles.Count == 0) return null;
        return tiles.OrderBy(p => (p.x - target.x) * (p.x - target.x) + (p.y - target.y) * (p.y - target.y))
                    .ThenBy(p => Math.Abs(p.x - start.x) + Math.Abs(p.y - start.y))
                    .ThenBy(p => p.y).ThenBy(p => p.x).First();
    }

    /// <summary>(width, height) of the map proper, in map coordinates.</summary>
    public (int w, int h) MapBounds => (Width - 2 * G.MapOffset - 1, Height - 2 * G.MapOffset);

    // map-coordinate conveniences for views
    public int CollisionAt(int x, int y) => Collision(x + G.MapOffset, y + G.MapOffset);
    public int ElevationAt(int x, int y) => Elevation(x + G.MapOffset, y + G.MapOffset);
    public int BehaviorAtMap(int x, int y) => BehaviorAt(x + G.MapOffset, y + G.MapOffset);
    public bool InBuffer(int x, int y) => Inside(x + G.MapOffset, y + G.MapOffset);
}

/// <summary>Reads MapGrid from memory, caching the metatile attribute table per tileset pair.</summary>
public sealed class GridReader(EmeraldData d)
{
    readonly Dictionary<(uint, uint), ushort[]> _attrCache = new();

    ushort[] Attributes(IMemory mem, uint layout)
    {
        uint primary = mem.U32(layout + 0x10), secondary = mem.U32(layout + 0x14);
        if (_attrCache.TryGetValue((primary, secondary), out var lut)) return lut;
        lut = new ushort[G.MetatilesTotal];
        foreach (var (baseIdx, ts) in new[] { (0, primary), (G.MetatilesInPrimary, secondary) })
        {
            if (ts == 0) continue;
            uint attrs = mem.U32(ts + 0x10);
            if (attrs == 0) continue;
            var raw = mem.Read(attrs, G.MetatilesInPrimary * 2);
            for (int i = 0; i < G.MetatilesInPrimary; i++) lut[baseIdx + i] = (ushort)(raw[2 * i] | raw[2 * i + 1] << 8);
        }
        return _attrCache[(primary, secondary)] = lut;
    }

    public MapGrid? Read(IMemory mem)
    {
        var S = d.Sym;
        uint bml = S["gBackupMapLayout"];
        uint w = mem.U32(bml), h = mem.U32(bml + 4), ptr = mem.U32(bml + 8);
        if (w is 0 or > 0x200 || h is 0 or > 0x200 || ptr is < 0x02000000 or >= 0x02040000) return null;
        var raw = mem.Read(ptr, (int)(w * h * 2));
        var blocks = new ushort[w * h];
        var behaviors = new byte[w * h];
        var lut = Attributes(mem, mem.U32(S["gMapHeader"]));
        for (int i = 0; i < blocks.Length; i++)
        {
            blocks[i] = (ushort)(raw[2 * i] | raw[2 * i + 1] << 8);
            behaviors[i] = (byte)(lut[Math.Min(blocks[i] & G.GridMetatileMask, G.MetatilesTotal - 1)] & 0xFF);
        }
        return new MapGrid(blocks, behaviors, (int)w, (int)h, mem.U8(S["sMapConnectionFlags"]), d);
    }
}
