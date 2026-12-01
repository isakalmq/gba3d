// What stands on the map, in terms a 3D view can dress: trees, flowers, signs, tall grass.
//
// The GBA map only has metatile ids, so this knows which ids of the General tileset (the
// primary tileset of Littleroot and most outdoor maps) draw trees, flowers and signs.
// Ids were read off the decomp's tileset data:
//   trees   2x2 metatiles: canopy 0x1D4-0x1D7 or overhanging canopy 0x1CE/0x1CF on top,
//           trunk pairs 0x1DC/0x1DD, 0x1E4/0x1E5, 0x1E6/0x1E7 below (0x1E4-0x1E7 are trunks
//           with the next tree's canopy drawn over them, as in packed forests)
//   flowers 0x004
//   signs   0x003
// Tall grass comes from the metatile behavior instead (MB_*GRASS with encounters), so it
// works in any tileset.
using System.Collections.Generic;

namespace Emerald.Bridge;

public enum FeatureKind { Tree, Flowers, Sign, TallGrass }

/// <summary>A feature at map coordinates. Trees are anchored at their trunk's left tile and
/// cover (X..X+1, Y-1..Y); everything else covers one tile.</summary>
public readonly record struct MapFeature(FeatureKind Kind, int X, int Y);

public static class MapFeatures
{
    public const int Flowers = 0x004, Sign = 0x003;
    static readonly HashSet<int> TrunkLeft = new() { 0x1DC, 0x1E4, 0x1E6 };
    static readonly HashSet<int> TrunkRight = new() { 0x1DD, 0x1E5, 0x1E7 };
    static readonly HashSet<int> TreeTiles = new()
    {
        0x1CE, 0x1CF, 0x1D4, 0x1D5, 0x1D6, 0x1D7, 0x1DC, 0x1DD, 0x1E4, 0x1E5, 0x1E6, 0x1E7,
    };

    /// <summary>Tall/long grass (encounter tiles that aren't water or cave floor).</summary>
    public static bool IsGrass(EmeraldData d, int behavior) =>
        d.Encounter.Contains(behavior) && !d.Surfable.Contains(behavior) &&
        d.MbNames.TryGetValue(behavior, out var n) && n.Contains("GRASS");

    static bool General(MapGrid g) => g.Data.Sym.TryGetValue("gTileset_General", out var a) && g.PrimaryTileset == a;

    /// <summary>True if (x, y) is drawn as part of a tree (so a view shouldn't draw a wall there).</summary>
    public static bool IsTreeTile(MapGrid g, int x, int y) => General(g) && TreeTiles.Contains(g.DrawnMetatileAt(x, y));

    public static bool IsFlowerTile(MapGrid g, int x, int y) => General(g) && g.DrawnMetatileAt(x, y) == Flowers;

    /// <summary>All features in the map buffer (the map plus the 7-tile margin of connected
    /// maps) and, outside it, in the border block the game draws there, out to
    /// <paramref name="margin"/> tiles beyond the buffer. Map coordinates.</summary>
    public static List<MapFeature> Find(MapGrid g, int margin = 0)
    {
        var outp = new List<MapFeature>();
        bool general = General(g);
        int O = G.MapOffset;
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
        return outp;
    }
}
