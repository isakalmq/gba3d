// Ledges (one-way ridges) as a 3D view needs them: for each ledge tile, which way it drops
// and which piece of the ridge it is (a straight run, an end, a corner).
//
// The game itself only knows behaviors: a tile you can jump over in one direction
// (MB_JUMP_SOUTH, ...), and the outside corners of a ledge (MB_JUMP_SOUTHEAST, ...), which
// look like ledges but can't be jumped. Inside corners, where a ridge turns back on the high
// side, are plain blocked tiles (Route 101's 0x06E). Their shape is read from the tiles
// around them, so none of this needs a tileset's metatile ids, and other games with the same
// behaviors work the same way.
//
// On the GBA the ridge runs through a ledge tile on the side it drops to (the lower half of
// a south ledge), with the high ground behind it. Each piece's ridge reaches its tile's edge
// at "ports" where it carries on into the next tile; two tiles join when they offer each
// other a port and drop the same way there.
using System.Collections.Generic;

namespace Emerald.Bridge;

/// <summary>Which piece of a ledge a tile is, seen from its low side: a straight run, its
/// left or right end, a ledge one tile long, or a corner. An outer corner turns around the
/// high ground (MB_JUMP_SOUTHEAST); an inner corner turns around the low ground.</summary>
public enum LedgeShape { Straight, EndLeft, EndRight, Single, OuterCorner, InnerCorner }

public static class Ledges
{
    /// <summary>A quarter turn counter-clockwise on the map as seen from above with north up
    /// (south, east, north, west): the way World3D's yaw turns a model.</summary>
    public static Dir Ccw(Dir d) => d switch
    {
        Dir.South => Dir.East, Dir.East => Dir.North, Dir.North => Dir.West, Dir.West => Dir.South, _ => Dir.None,
    };

    public static Dir Cw(Dir d) => Ccw(Ccw(Ccw(d)));
    public static Dir Opposite(Dir d) => Ccw(Ccw(d));

    /// <summary>The ports of a piece: where its ridge leaves the tile, and which way the ridge
    /// drops there. <paramref name="facing"/> is the piece's turn: a straight run's drop, and
    /// for corners the drop such that the low side lies between it and its Ccw.
    /// Straight: ports Ccw(f) and Cw(f), both dropping f. Outer corner (f = south is the south-east
    /// corner of the high ground): ports west (dropping south) and north (dropping east). Inner
    /// corner (f = south: the low ground's north-west corner): ports east (dropping south) and
    /// south (dropping east).</summary>
    public static (Dir port, Dir drop)[] Ports(LedgeShape shape, Dir f) => shape switch
    {
        LedgeShape.Straight => new[] { (Ccw(f), f), (Cw(f), f) },
        LedgeShape.EndLeft => new[] { (Ccw(f), f) },
        LedgeShape.EndRight => new[] { (Cw(f), f) },
        LedgeShape.OuterCorner => new[] { (Opposite(Ccw(f)), f), (Opposite(f), Ccw(f)) },
        LedgeShape.InnerCorner => new[] { (Ccw(f), f), (f, Ccw(f)) },
        _ => System.Array.Empty<(Dir, Dir)>(),
    };

    static readonly (string name, Dir drop)[] Jumps =
    {
        ("MB_JUMP_SOUTH", Dir.South), ("MB_JUMP_NORTH", Dir.North), ("MB_JUMP_EAST", Dir.East), ("MB_JUMP_WEST", Dir.West),
    };

    /// <summary>An outside corner drops two ways; its facing is the one whose Ccw is the other.</summary>
    static readonly (string name, Dir facing)[] Corners =
    {
        ("MB_JUMP_SOUTHEAST", Dir.South), ("MB_JUMP_NORTHEAST", Dir.East),
        ("MB_JUMP_NORTHWEST", Dir.North), ("MB_JUMP_SOUTHWEST", Dir.West),
    };

    /// <summary>Every ledge tile in the map buffer, in map coordinates, with its shape and
    /// facing (MapFeature.Facing, MapFeature.Ledge).</summary>
    public static List<MapFeature> Find(MapGrid g)
    {
        var d = g.Data;
        var jump = new Dictionary<int, Dir>();
        foreach (var (name, drop) in Jumps) if (d.Mb.TryGetValue(name, out var b)) jump[b] = drop;
        var corner = new Dictionary<int, Dir>();
        foreach (var (name, f) in Corners) if (d.Mb.TryGetValue(name, out var b)) corner[b] = f;

        // 1. what the behaviors say: runs (shape settled below) and outside corners
        var pieces = new Dictionary<(int x, int y), (LedgeShape shape, Dir f)>();
        for (int by = 0; by < g.Height; by++)
        for (int bx = 0; bx < g.Width; bx++)
        {
            if (!g.Defined(bx, by)) continue;
            int beh = g.BehaviorAt(bx, by);
            if (jump.TryGetValue(beh, out var drop)) pieces[(bx, by)] = (LedgeShape.Straight, drop);
            else if (corner.TryGetValue(beh, out var f)) pieces[(bx, by)] = (LedgeShape.OuterCorner, f);
        }

        // 2. corners with no ledge behavior: a blocked tile two ridges run into at a right angle
        var inferred = new Dictionary<(int x, int y), (LedgeShape shape, Dir f)>();
        for (int by = 0; by < g.Height; by++)
        for (int bx = 0; bx < g.Width; bx++)
        {
            if (pieces.ContainsKey((bx, by)) || !g.Defined(bx, by) || g.Collision(bx, by) == 0) continue;
            if (MapFeatures.IsTreeTile(g, bx - G.MapOffset, by - G.MapOffset)) continue;
            var incoming = new List<(Dir port, Dir drop)>();
            foreach (var p in new[] { Dir.South, Dir.North, Dir.West, Dir.East })
            {
                var (dx, dy) = G.Vec(p);
                if (!pieces.TryGetValue((bx + dx, by + dy), out var n)) continue;
                foreach (var (np, ndrop) in Ports(n.shape, n.f))
                    if (np == Opposite(p)) incoming.Add((p, ndrop));
            }
            if (incoming.Count != 2) continue;
            var (p1, d1) = incoming[0];
            var (p2, d2) = incoming[1];
            if (p2 == p1 || p2 == Opposite(p1)) continue;          // not a turn
            if (d1 == p2 && d2 == p1)                              // the low ground is between the ports
                inferred[(bx, by)] = (LedgeShape.InnerCorner, Ccw(p1) == p2 ? p1 : p2);
            else if (d1 == Opposite(p2) && d2 == Opposite(p1))     // the high ground is between them
            {
                Dir o1 = Opposite(p1), o2 = Opposite(p2);
                inferred[(bx, by)] = (LedgeShape.OuterCorner, Ccw(o1) == o2 ? o1 : o2);
            }
        }
        foreach (var (k, v) in inferred) pieces[k] = v;

        // 3. a run's shape: which of its two ports carry on into a neighbour
        var outp = new List<MapFeature>();
        foreach (var ((bx, by), (piece, f)) in pieces)
        {
            var shape = piece;
            if (shape == LedgeShape.Straight)
            {
                bool left = Joins(pieces, bx, by, Ccw(f), f), right = Joins(pieces, bx, by, Cw(f), f);
                shape = (left, right) switch
                {
                    (true, true) => LedgeShape.Straight,
                    (true, false) => LedgeShape.EndLeft,
                    (false, true) => LedgeShape.EndRight,
                    _ => LedgeShape.Single,
                };
            }
            outp.Add(new MapFeature(FeatureKind.Ledge, bx - G.MapOffset, by - G.MapOffset, Facing: f, Ledge: shape));
        }
        outp.Sort((a, b) => a.Y != b.Y ? a.Y.CompareTo(b.Y) : a.X.CompareTo(b.X));
        return outp;
    }

    /// <summary>True if the ridge leaving (bx, by) at <paramref name="port"/>, dropping
    /// <paramref name="drop"/>, carries on into the neighbour there.</summary>
    static bool Joins(Dictionary<(int, int), (LedgeShape shape, Dir f)> pieces, int bx, int by, Dir port, Dir drop)
    {
        var (dx, dy) = G.Vec(port);
        if (!pieces.TryGetValue((bx + dx, by + dy), out var n)) return false;
        // a neighbouring run offers both of its side ports until its own shape is known
        foreach (var (np, ndrop) in Ports(n.shape, n.f))
            if (np == Opposite(port) && ndrop == drop) return true;
        return false;
    }
}
