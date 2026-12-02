// What stands on the map, in terms a 3D view can dress: trees, flowers, signs, tall grass,
// and Littleroot's two houses with their mailboxes.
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
// Littleroot's houses are matched by their whole 5x5 block of metatiles (HouseDoorRight /
// HouseDoorLeft, from data/layouts/LittlerootTown/map.bin). The ids are in the Petalburg
// secondary tileset, which Littleroot shares with Oldale, Petalburg and Routes 101-103,
// none of which has these blocks; a whole-block match on a General-tileset map is specific
// enough without knowing the secondary tileset. A sign (0x003) on the door side of a
// house's front row is its mailbox.
using System.Collections.Generic;

namespace Emerald.Bridge;

public enum FeatureKind { Tree, Flowers, Sign, TallGrass, House, Mailbox }

/// <summary>A feature at map coordinates. Trees are anchored at their trunk's left tile and
/// cover (X..X+1, Y-1..Y). Houses are anchored at the top-left of their 5x5 block and cover
/// (X..X+4, Y..Y+4): the top row is roof the player walks behind, the other four are the
/// building, with the door in the bottom row. A house is <paramref name="Mirrored"/> when its
/// door is on the left (May's house), the mirror image of Brendan's. Everything else covers one tile.</summary>
public readonly record struct MapFeature(FeatureKind Kind, int X, int Y, bool Mirrored = false);

public static class MapFeatures
{
    public const int PlainGrass = 0x001, Flowers = 0x004, Sign = 0x003;
    static readonly HashSet<int> TrunkLeft = new() { 0x1DC, 0x1E4, 0x1E6 };
    static readonly HashSet<int> TrunkRight = new() { 0x1DD, 0x1E5, 0x1E7 };
    static readonly HashSet<int> TreeTiles = new()
    {
        0x1CE, 0x1CF, 0x1D4, 0x1D5, 0x1D6, 0x1D7, 0x1DC, 0x1DD, 0x1E4, 0x1E5, 0x1E6, 0x1E7,
    };

    /// <summary>Brendan's house in Littleroot (door in column 3 of the bottom row, mailbox
    /// to the right), by row; HouseDoorLeft is May's, its mirror image.</summary>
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

    static bool Matches(MapGrid g, int bx, int by, int[,] block)
    {
        for (int j = 0; j < HouseSize; j++)
        for (int i = 0; i < HouseSize; i++)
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

    /// <summary>True if (x, y) is a sign (or mailbox), which a view dresses rather than drawing a wall.</summary>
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
        // houses first, so the signs beside their doors can be told apart as mailboxes
        var mailboxes = new HashSet<(int, int)>();
        if (general)
            for (int by = 0; by + HouseSize <= g.Height; by++)
            for (int bx = 0; bx + HouseSize <= g.Width; bx++)
            {
                if (g.Metatile(bx, by) != HouseDoorRight[0, 0]) continue;
                bool right = Matches(g, bx, by, HouseDoorRight);
                if (!right && !Matches(g, bx, by, HouseDoorLeft)) continue;
                outp.Add(new MapFeature(FeatureKind.House, bx - O, by - O, Mirrored: !right));
                mailboxes.Add((right ? bx - O + HouseSize : bx - O - 1, by - O + HouseSize - 1));
            }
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
                if (mt == Sign)
                {
                    outp.Add(new MapFeature(mailboxes.Contains((x, y)) ? FeatureKind.Mailbox : FeatureKind.Sign, x, y));
                    continue;
                }
            }
            if (g.Defined(bx, by) && g.Collision(bx, by) == 0 && IsGrass(g.Data, g.BehaviorAt(bx, by)))
                outp.Add(new MapFeature(FeatureKind.TallGrass, x, y));
        }
        return outp;
    }
}
