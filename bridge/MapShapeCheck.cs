// Checks a solved MapShape against what the game says about the map: things that must hold
// whatever the solver does, so a change can be judged on every map at once (tools/mapcheck)
// instead of by walking around in 3D. Walkability, elevations and ledges are the game's own
// data; only the heights come from MapShape.
using System;
using System.Collections.Generic;

namespace Emerald.Bridge;

public enum ShapeRule
{
    /// <summary>A south-facing cliff the solved heights contradict (MapShape.ConflictTiles).</summary>
    Cliff,
    /// <summary>Two tiles the game lets you walk between are at different heights.</summary>
    Step,
    /// <summary>Stairs that don't climb, or don't meet the ground at their bottom or top.</summary>
    Stairs,
    /// <summary>A cliff face that doesn't stand above the walkable ground in front of it (a
    /// notch or a pit in a rock wall).</summary>
    Face,
    /// <summary>A ledge jump that lands higher, or more than a level lower, than it starts.</summary>
    Ledge,
}

/// <summary>One failed check at map tile (X, Y).</summary>
public readonly record struct ShapeFailure(ShapeRule Rule, int X, int Y, string Note)
{
    public override string ToString() => $"{Rule.ToString().ToLowerInvariant()} ({X},{Y}) {Note}";
}

public static class MapShapeCheck
{
    static readonly (Dirs d, int dx, int dy)[] Steps = { (Dirs.N, 0, -1), (Dirs.E, 1, 0), (Dirs.S, 0, 1), (Dirs.W, -1, 0) };

    static (int dx, int dy) Delta(Dirs d) => d switch { Dirs.N => (0, -1), Dirs.S => (0, 1), Dirs.E => (1, 0), _ => (-1, 0) };
    static Dirs Opp(Dirs d) => d switch { Dirs.N => Dirs.S, Dirs.S => Dirs.N, Dirs.E => Dirs.W, Dirs.W => Dirs.E, _ => Dirs.None };

    /// <summary>The direction a ledge tile is jumped in, from its behaviour's name (MB_JUMP_SOUTH…).</summary>
    static Dirs JumpDir(MapGrid g, int x, int y)
    {
        if (!g.Data.MbNames.TryGetValue(g.BehaviorAtMap(x, y), out var name) || !name.StartsWith("MB_JUMP_")) return Dirs.None;
        return name[8..] switch { "NORTH" => Dirs.N, "SOUTH" => Dirs.S, "EAST" => Dirs.E, "WEST" => Dirs.W, _ => Dirs.None };
    }

    /// <summary>The way a staircase climbs (as MapShape reads it: north if it says north).</summary>
    static Dirs StairsUp(TileShape s) => (s.Up & Dirs.N) != 0 ? Dirs.N : s.Up;

    public static List<ShapeFailure> Run(MapGrid g, MapShape m)
    {
        var fails = new List<ShapeFailure>();
        var (w, h) = g.MapBounds;
        bool In(int x, int y) => x >= 0 && y >= 0 && x < w && y < h && g.DefinedAt(x, y);
        bool Walk(int x, int y) => In(x, y) && g.CollisionAt(x, y) == 0 && JumpDir(g, x, y) == Dirs.None;
        bool Stairs(int x, int y) => m.ShapeAt(x, y).Kind == ShapeKind.Stairs;

        foreach (var (x, y) in m.ConflictTiles)
            fails.Add(new(ShapeRule.Cliff, x, y, $"drawn {m.ShapeAt(x, y).Kind.ToString().ToLowerInvariant()}, solved {m.Level(x, y)}"));

        for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++)
        {
            if (!In(x, y)) continue;
            var s = m.ShapeAt(x, y);

            // stairs climb
            if (s.Kind == ShapeKind.Stairs && m.BottomLevel(x, y) >= m.Level(x, y))
                fails.Add(new(ShapeRule.Stairs, x, y, $"flat: {m.BottomLevel(x, y)} to {m.Level(x, y)}"));

            // walkable neighbours (each pair once: east and south)
            foreach (var (d, dx, dy) in Steps)
            {
                if (d is Dirs.N or Dirs.W) continue;
                int bx = x + dx, by = y + dy;
                if (!Walk(x, y) || !Walk(bx, by) || !MapShape.Compatible(g.ElevationAt(x, y), g.ElevationAt(bx, by))) continue;
                bool sa = Stairs(x, y), sb = Stairs(bx, by);
                if (!sa && !sb)
                {
                    if (m.Level(x, y) != m.Level(bx, by))
                        fails.Add(new(ShapeRule.Step, x, y, $"{m.Level(x, y)} next to ({bx},{by}) at {m.Level(bx, by)}"));
                    continue;
                }
                // a staircase meets what is above it at its top and what is below at its bottom
                // (stairs side by side climb together)
                if (sa && sb && StairsUp(s) == StairsUp(m.ShapeAt(bx, by)) && (StairsUp(s) & (d | Opp(d))) == 0)
                {
                    if (m.Level(x, y) != m.Level(bx, by) || m.BottomLevel(x, y) != m.BottomLevel(bx, by))
                        fails.Add(new(ShapeRule.Stairs, x, y, $"beside ({bx},{by}) but climbing differently"));
                    continue;
                }
                CheckEnd(x, y, bx, by, d);
                CheckEnd(bx, by, x, y, Opp(d));
            }

            // faces stand above the walkable ground they face
            if (s.Kind == ShapeKind.Face)
                foreach (var (d, _, _) in Steps)
                {
                    if ((s.Up & d) == 0) continue;
                    var (dx, dy) = Delta(Opp(d));
                    int fx = x + dx, fy = y + dy;
                    if (Walk(fx, fy) && m.ShapeAt(fx, fy).Kind == ShapeKind.None && m.Level(x, y) <= m.Level(fx, fy))
                        fails.Add(new(ShapeRule.Face, x, y, $"{m.Level(x, y)} over ({fx},{fy}) at {m.Level(fx, fy)}"));
                }

            // ledges: jumped from the tile before to the tile after, downhill or level
            var jump = JumpDir(g, x, y);
            if (jump != Dirs.None)
            {
                var (dx, dy) = Delta(jump);
                int ax = x - dx, ay = y - dy, bx = x + dx, by = y + dy;
                if (In(ax, ay) && In(bx, by))
                {
                    int drop = m.Level(ax, ay) - m.Level(bx, by);
                    if (drop < 0 || drop > 1)
                        fails.Add(new(ShapeRule.Ledge, x, y, $"from {m.Level(ax, ay)} to {m.Level(bx, by)}"));
                }
            }
        }
        return fails;

        // (x, y) is stairs, (ox, oy) the walkable tile next to it in direction d
        void CheckEnd(int x, int y, int ox, int oy, Dirs d)
        {
            if (!Stairs(x, y)) return;
            var up = StairsUp(m.ShapeAt(x, y));
            int other = Stairs(ox, oy) ? (d == up ? m.BottomLevel(ox, oy) : m.Level(ox, oy)) : m.Level(ox, oy);
            if (d == up && m.Level(x, y) != other)
                fails.Add(new(ShapeRule.Stairs, x, y, $"top {m.Level(x, y)}, ({ox},{oy}) above at {other}"));
            else if (d == Opp(up) && m.BottomLevel(x, y) != other)
                fails.Add(new(ShapeRule.Stairs, x, y, $"bottom {m.BottomLevel(x, y)}, ({ox},{oy}) below at {other}"));
        }
    }
}
