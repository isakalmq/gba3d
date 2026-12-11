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
//
// The work happens in the native bridge (native/src/ledges.cpp).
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
    public static Dir Ccw(Dir d) => (Dir)Native.br_ledge_ccw((int)d);

    public static Dir Cw(Dir d) => Ccw(Ccw(Ccw(d)));
    public static Dir Opposite(Dir d) => Ccw(Ccw(d));

    /// <summary>The ports of a piece: where its ridge leaves the tile, and which way the ridge
    /// drops there. <paramref name="facing"/> is the piece's turn: a straight run's drop, and
    /// for corners the drop such that the low side lies between it and its Ccw.
    /// Straight: ports Ccw(f) and Cw(f), both dropping f. Outer corner (f = south is the south-east
    /// corner of the high ground): ports west (dropping south) and north (dropping east). Inner
    /// corner (f = south: the low ground's north-west corner): ports east (dropping south) and
    /// south (dropping east).</summary>
    public static (Dir port, Dir drop)[] Ports(LedgeShape shape, Dir f)
    {
        var raw = new int[4];
        int n = (int)Native.br_ledge_ports((int)shape, (int)f, raw);
        var outp = new (Dir, Dir)[n];
        for (int i = 0; i < n; i++) outp[i] = ((Dir)raw[2 * i], (Dir)raw[2 * i + 1]);
        return outp;
    }

    /// <summary>Every ledge tile in the map buffer, in map coordinates, with its shape and
    /// facing (MapFeature.Facing, MapFeature.Ledge).</summary>
    public static List<MapFeature> Find(MapGrid g) =>
        MapFeatures.TakeFeatures(Native.br_ledges_find(g.Handle, out var n), n);
}
