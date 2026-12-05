// What stands on the map, in terms a 3D view can dress: trees, flowers, signs, tall grass,
// Littleroot's buildings (the two houses and Professor Birch's lab), and ledges (Ledges.cs).
//
// The GBA map only has metatile ids, so this knows which ids of the General tileset (the
// primary tileset of Littleroot and most outdoor maps) draw trees, flowers and signs.
// Ids were read off the decomp's tileset data:
//   trees   2x2 metatiles: canopy 0x1D4-0x1D7 or overhanging canopy 0x1CE/0x1CF on top,
//           trunk pairs 0x1DC/0x1DD, 0x1E4/0x1E5, 0x1E6/0x1E7 below (0x1E4-0x1E7 are trunks
//           with the next tree's canopy drawn over them, as in packed forests)
//   flowers 0x004
//   signs   0x003
//   plain grass 0x001 (for the views' tufts)
// Tall grass comes from the metatile behavior instead (MB_*GRASS with encounters), so it
// works in any tileset.
//
// Littleroot's buildings are matched by their whole block of metatiles (Buildings: the
// houses' 5x5 HouseDoorRight / HouseDoorLeft and the lab's 7x5 BirchsLab, from
// data/layouts/LittlerootTown/map.bin). The ids are in the Petalburg secondary tileset,
// which Littleroot shares with Oldale, Petalburg and Routes 101-103, none of which has these
// blocks; a whole-block match on a General-tileset map is specific enough without knowing
// the secondary tileset. These blocks are Emerald's; another game supplies its own table.
using System.Collections.Generic;

namespace Emerald.Bridge;

public enum FeatureKind { Tree, Flowers, Sign, TallGrass, House, Lab, Ledge }

/// <summary>A feature at map coordinates. Trees are anchored at their trunk's left tile and
/// cover (X..X+1, Y-1..Y). Buildings (a house, the lab) are anchored at the top-left of their
/// block and cover <see cref="MapFeatures.BlockSize"/> tiles from there: the top row is roof the
/// player walks behind, the rows below are the building, with the door in the bottom row. A
/// house is <paramref name="Mirrored"/> when its door is on the left (May's house), the mirror
/// image of Brendan's. A ledge tile has the piece of the ledge it is (<paramref name="Ledge"/>)
/// and its turn (<paramref name="Facing"/>: the way a run drops; see Ledges.Ports for corners).
/// Everything else covers one tile.</summary>
public readonly record struct MapFeature(FeatureKind Kind, int X, int Y, bool Mirrored = false,
                                         Dir Facing = Dir.None, LedgeShape Ledge = LedgeShape.Straight);

/// <summary>A building found by its whole block of metatiles (by row, top row first).</summary>
public sealed record BuildingBlock(FeatureKind Kind, int[,] Block, bool Mirrored = false)
{
    public int Width => Block.GetLength(1);
    public int Height => Block.GetLength(0);
}

public static class MapFeatures
{
    public const int PlainGrass = 0x001, Flowers = 0x004, Sign = 0x003;
    static readonly HashSet<int> TrunkLeft = new() { 0x1DC, 0x1E4, 0x1E6 };
    static readonly HashSet<int> TrunkRight = new() { 0x1DD, 0x1E5, 0x1E7 };
    static readonly HashSet<int> TreeTiles = new()
    {
        0x1CE, 0x1CF, 0x1D4, 0x1D5, 0x1D6, 0x1D7, 0x1DC, 0x1DD, 0x1E4, 0x1E5, 0x1E6, 0x1E7,
    };

    /// <summary>Brendan's house in Littleroot (door in column 3 of the bottom row), by row;
    /// HouseDoorLeft is May's, its mirror image.</summary>
    public static readonly int[,] HouseDoorRight =
    {
        { 0x208, 0x209, 0x209, 0x209, 0x20A },
        { 0x210, 0x211, 0x211, 0x211, 0x212 },
        { 0x218, 0x219, 0x219, 0x219, 0x21A },
        { 0x222, 0x232, 0x230, 0x240, 0x221 },
        { 0x22A, 0x23A, 0x238, 0x248, 0x229 },
    };
    public static readonly int[,] HouseDoorLeft =
    {
        { 0x208, 0x209, 0x209, 0x209, 0x20A },
        { 0x210, 0x211, 0x211, 0x211, 0x212 },
        { 0x218, 0x219, 0x219, 0x219, 0x21A },
        { 0x220, 0x240, 0x231, 0x232, 0x223 },
        { 0x228, 0x248, 0x239, 0x23A, 0x22B },
    };
    public const int HouseSize = 5;

    /// <summary>Professor Birch's lab (columns 3-9, rows 12-16 of Littleroot): the roof row with
    /// the top of its vent, two more rows of roof, then the wall with the door in column 4 of
    /// the bottom row.</summary>
    public static readonly int[,] BirchsLab =
    {
        { 0x20C, 0x242, 0x243, 0x20D, 0x20D, 0x20D, 0x20E },
        { 0x214, 0x24A, 0x24B, 0x215, 0x215, 0x215, 0x216 },
        { 0x214, 0x215, 0x215, 0x215, 0x215, 0x215, 0x216 },
        { 0x21E, 0x20F, 0x20F, 0x22C, 0x241, 0x22D, 0x21F },
        { 0x226, 0x217, 0x217, 0x234, 0x249, 0x235, 0x227 },
    };

    /// <summary>The buildings Find looks for.</summary>
    public static readonly BuildingBlock[] Buildings =
    {
        new(FeatureKind.House, HouseDoorRight),
        new(FeatureKind.House, HouseDoorLeft, Mirrored: true),
        new(FeatureKind.Lab, BirchsLab),
    };

    /// <summary>The tiles a feature covers from its anchor: a building's block, else one tile.</summary>
    public static (int Width, int Height) BlockSize(FeatureKind kind)
    {
        foreach (var b in Buildings)
            if (b.Kind == kind) return (b.Width, b.Height);
        return (1, 1);
    }

    static bool Matches(MapGrid g, int bx, int by, int[,] block)
    {
        for (int j = 0; j < block.GetLength(0); j++)
        for (int i = 0; i < block.GetLength(1); i++)
            if (!g.Defined(bx + i, by + j) || g.Metatile(bx + i, by + j) != block[j, i]) return false;
        return true;
    }

    /// <summary>Tall/long grass (encounter tiles that aren't water or cave floor).</summary>
    public static bool IsGrass(EmeraldData d, int behavior) =>
        d.Encounter.Contains(behavior) && !d.Surfable.Contains(behavior) &&
        d.MbNames.TryGetValue(behavior, out var n) && n.Contains("GRASS");

    static bool General(MapGrid g) => g.Data.Sym.TryGetValue("gTileset_General", out var a) && g.PrimaryTileset == a;

    /// <summary>True if (x, y) is drawn as part of a tree (so a view shouldn't draw a wall there).</summary>
    public static bool IsTreeTile(MapGrid g, int x, int y) => General(g) && TreeTiles.Contains(g.DrawnMetatileAt(x, y));

    public static bool IsFlowerTile(MapGrid g, int x, int y) => General(g) && g.DrawnMetatileAt(x, y) == Flowers;

    /// <summary>True if (x, y) is a sign, which a view dresses rather than drawing a wall.</summary>
    public static bool IsSignTile(MapGrid g, int x, int y) => General(g) && g.DrawnMetatileAt(x, y) == Sign;

    /// <summary>True if (x, y) is plain short grass, the General tileset's ground. Other
    /// tilesets (indoor maps) use the same metatile id for something else.</summary>
    public static bool IsPlainGrass(MapGrid g, int x, int y) => General(g) && g.DrawnMetatileAt(x, y) == PlainGrass;

    /// <summary>All features in the map buffer (the map plus the 7-tile margin of connected
    /// maps) and, outside it, in the border block the game draws there, out to
    /// <paramref name="margin"/> tiles beyond the buffer. Map coordinates.</summary>
    public static List<MapFeature> Find(MapGrid g, int margin = 0)
    {
        var outp = new List<MapFeature>();
        bool general = General(g);
        int O = G.MapOffset;
        if (general)
            foreach (var b in Buildings)
                for (int by = 0; by + b.Height <= g.Height; by++)
                for (int bx = 0; bx + b.Width <= g.Width; bx++)
                    if (g.Metatile(bx, by) == b.Block[0, 0] && Matches(g, bx, by, b.Block))
                        outp.Add(new MapFeature(b.Kind, bx - O, by - O, b.Mirrored));
        for (int by = -margin; by < g.Height + margin; by++)
        for (int bx = -margin; bx < g.Width + margin; bx++)
        {
            int x = bx - O, y = by - O;
            int mt = g.DrawnMetatile(bx, by);
            if (general)
            {
                if (TrunkLeft.Contains(mt) && TrunkRight.Contains(g.DrawnMetatile(bx + 1, by)))
                {
                    outp.Add(new MapFeature(FeatureKind.Tree, x, y));
                    continue;
                }
                if (mt == Flowers) { outp.Add(new MapFeature(FeatureKind.Flowers, x, y)); continue; }
                if (mt == Sign) { outp.Add(new MapFeature(FeatureKind.Sign, x, y)); continue; }
            }
            if (g.Defined(bx, by) && g.Collision(bx, by) == 0 && IsGrass(g.Data, g.BehaviorAt(bx, by)))
                outp.Add(new MapFeature(FeatureKind.TallGrass, x, y));
        }
        outp.AddRange(Ledges.Find(g));
        return outp;
    }
}
