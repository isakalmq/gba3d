// What stands on the map, in terms a 3D view can dress: trees, flowers, signs, tall grass,
// and Littleroot's two houses.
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
// enough without knowing the secondary tileset.
//
// The General tileset also draws the buildings that towns across Hoenn share: the Pokémon
// Center, the Poké Mart, the Petalburg/Mauville/Mossdeep gym and a plain red-roofed house
// (4 or 5 tiles wide, door and windows). They are matched by whole blocks too (the ids were
// read from the decomp with tools/render_map.py --dump, and checked against every layout of
// the game: Petalburg, Slateport, Mauville, Fortree, Mossdeep, Lavaridge, Oldale ... have
// them). Petalburg also shows the Petalburg secondary tileset's hedges, which is why those
// need a tileset check: ids of 512 and up mean something else in every other secondary
// tileset. Vegetable beds (0x007) and the gym's roadside sign (0x130 over 0x131) are
// single metatiles of the General tileset.
using System.Collections.Generic;
using System.Linq;

namespace Emerald.Bridge;

public enum FeatureKind { Tree, Flowers, Sign, TallGrass, House, Building, Hedge, Planter, GymSign }

/// <summary>A feature at map coordinates. Trees are anchored at their trunk's left tile and
/// cover (X..X+1, Y-1..Y). Houses are anchored at the top-left of their 5x5 block and cover
/// (X..X+4, Y..Y+4): the top row is roof the player walks behind, the other four are the
/// building, with the door in the bottom row. A house is <paramref name="Mirrored"/> when its
/// door is on the left (May's house), the mirror image of Brendan's. Everything else covers one tile.</summary>
public readonly record struct MapFeature(FeatureKind Kind, int X, int Y, bool Mirrored = false, string Model = "");

/// <summary>A shared building drawn as a model (<see cref="FeatureKind.Building"/>): the size of its
/// block of metatiles, and where the model's origin is relative to the block's top-left corner,
/// in tiles (the middle of what the player can't walk through, at ground level). A feature
/// is anchored at the block's top-left tile; <see cref="MapFeature.Mirrored"/> flips the model about
/// the origin (a house with its door on the right).</summary>
public sealed record BuildingKind(string Model, int Width, int Height, float OriginX, float OriginY);

public static class MapFeatures
{
    public const int PlainGrass = 0x001, Flowers = 0x004, Sign = 0x003;
    static readonly HashSet<int> TrunkLeft = new() { 0x1DC, 0x1E4, 0x1E6, 0x1F3 };
    static readonly HashSet<int> TrunkRight = new() { 0x1DD, 0x1E5, 0x1E7, 0x1F2 };
    static readonly HashSet<int> PetalburgTrunkLeft = new() { 0x24D, 0x255, 0x256 };
    static readonly HashSet<int> PetalburgTrunkRight = new() { 0x24E };
    static readonly HashSet<int> TreeTiles = new()
    {
        0x1CE, 0x1CF, 0x1D4, 0x1D5, 0x1D6, 0x1D7, 0x1DC, 0x1DD, 0x1E4, 0x1E5, 0x1E6, 0x1E7,
        0x1F2, 0x1F3, 0x1FC, 0x1FD,
    };
    // trunk tiles of the Petalburg tileset that sit in a hedge line (a tree's trunk drawn over the hedge)
    static readonly HashSet<int> PetalburgTreeTiles = new() { 0x24D, 0x24E, 0x255, 0x256 };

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

    // The shared buildings of the General tileset, by whole block (rows of metatile ids).
    public static readonly BuildingKind PokemonCenter = new("pokemon_center", 4, 4, 2f, 2.5f);
    public static readonly BuildingKind PokeMart = new("poke_mart", 4, 3, 2f, 1.5f);
    /// <summary>The gym of Petalburg (also Mauville's and Mossdeep's). Its origin is the middle of the
    /// 6x4 main hall; the entrance bay in the bottom row sticks out in front of it.</summary>
    public static readonly BuildingKind PetalburgGym = new("petalburg_gym", 6, 5, 3f, 2f);
    public static readonly BuildingKind House4 = new("house_4", 4, 4, 2f, 2.5f);
    public static readonly BuildingKind House5 = new("house_5", 5, 4, 2.5f, 2.5f);
    public static readonly IReadOnlyList<BuildingKind> Buildings = new[] { PokemonCenter, PokeMart, PetalburgGym, House4, House5 };

    static readonly (BuildingKind kind, int[,] block)[] FixedBuildings =
    {
        (PokemonCenter, new[,]
        {
            { 0x048, 0x049, 0x04A, 0x04B },
            { 0x050, 0x051, 0x052, 0x053 },
            { 0x058, 0x059, 0x05A, 0x05B },
            { 0x060, 0x061, 0x062, 0x063 },
        }),
        (PokeMart, new[,]
        {
            { 0x030, 0x031, 0x032, 0x033 },
            { 0x038, 0x039, 0x03A, 0x03B },
            { 0x060, 0x041, 0x042, 0x043 },
        }),
        (PetalburgGym, new[,]
        {
            { 0x1AA, 0x1AB, 0x1AB, 0x1AB, 0x1AB, 0x1AC },
            { 0x1B2, 0x1B3, 0x1B3, 0x1B3, 0x1B3, 0x1B4 },
            { 0x1B8, 0x1B9, 0x1BA, 0x1B3, 0x1BB, 0x1BC },
            { 0x1C0, 0x1C1, 0x1C2, 0x1C5, 0x1C3, 0x1C4 },
            { 0x1C8, 0x1C9, 0x1CA, 0x1CD, 0x1CB, 0x1CC },
        }),
    };

    // The plain house: a ridge row (0x008 0x009.. 0x00A), a roof row, a wall row and the facade
    // row, whose middle columns are each a door (0x019 over 0x021) or a window (0x00B over 0x013).
    const int HouseRidgeL = 0x008, HouseRidge = 0x009, HouseRidgeR = 0x00A,
              HouseRoofL = 0x010, HouseRoof = 0x011, HouseRoofR = 0x012,
              HouseWallL = 0x018, HouseDoorTop = 0x019, HouseWindowTop = 0x00B, HouseWallR = 0x01A,
              HouseBaseL = 0x020, HouseDoorBase = 0x021, HouseWindowBase = 0x013, HouseBaseR = 0x022;

    // single metatiles of the General tileset
    public const int Planter = 0x007, GymSignTop = 0x130, GymSignBottom = 0x131;
    // sand ground: the corners, edges and middles of the path blocks
    static readonly HashSet<int> PathTiles = new() { 0x118, 0x119, 0x11A, 0x120, 0x121, 0x122, 0x128, 0x129, 0x12A };

    // Petalburg secondary tileset (ids from 512): clipped hedges (collidable), the sand path's
    // odd pieces, and the tree trunks that stand in a hedge line
    static readonly HashSet<int> HedgeTiles = new() { 0x23F, 0x244, 0x245, 0x246, 0x24C, 0x254, 0x264, 0x265, 0x266 };
    static readonly HashSet<int> PetalburgPathTiles = new() { 0x201, 0x252, 0x253 };

    static bool Matches(MapGrid g, int bx, int by, int[,] block)
    {
        int h = block.GetLength(0), w = block.GetLength(1);
        for (int j = 0; j < h; j++)
        for (int i = 0; i < w; i++)
            if (!g.Defined(bx + i, by + j) || g.Metatile(bx + i, by + j) != block[j, i]) return false;
        return true;
    }

    /// <summary>The plain house whose ridge row's left end is at (bx, by), if there is one and a
    /// model fits it: 4 wide with the door in column 1 (<see cref="House4"/>) or, mirrored, in column 2,
    /// or 5 wide with a window, the door and a window (<see cref="House5"/>).</summary>
    static (BuildingKind kind, bool mirrored)? PlainHouse(MapGrid g, int bx, int by)
    {
        int At(int i, int j) => g.Defined(bx + i, by + j) ? g.Metatile(bx + i, by + j) : -1;
        if (At(0, 0) != HouseRidgeL) return null;
        int w = 1;
        while (At(w, 0) == HouseRidge) w++;
        if (At(w, 0) != HouseRidgeR) return null;
        w++;
        if (At(0, 1) != HouseRoofL || At(w - 1, 1) != HouseRoofR || At(0, 2) != HouseWallL || At(w - 1, 2) != HouseWallR
            || At(0, 3) != HouseBaseL || At(w - 1, 3) != HouseBaseR) return null;
        string cols = "";
        for (int i = 1; i < w - 1; i++)
        {
            if (At(i, 1) != HouseRoof) return null;
            cols += (At(i, 2), At(i, 3)) switch
            {
                (HouseDoorTop, HouseDoorBase) => 'D',
                (HouseWindowTop, HouseWindowBase) => 'w',
                _ => '?',
            };
        }
        return cols switch
        {
            "Dw" => (House4, false),
            "wD" => (House4, true),
            "wDw" => (House5, false),
            _ => null,
        };
    }

    /// <summary>Tall/long grass (encounter tiles that aren't water or cave floor).</summary>
    public static bool IsGrass(EmeraldData d, int behavior) =>
        d.Encounter.Contains(behavior) && !d.Surfable.Contains(behavior) &&
        d.MbNames.TryGetValue(behavior, out var n) && n.Contains("GRASS");

    static bool General(MapGrid g) => g.Data.Sym.TryGetValue("gTileset_General", out var a) && g.PrimaryTileset == a;

    /// <summary>True for a map on the General tileset with the Petalburg secondary tileset, which
    /// Littleroot, Oldale, Petalburg and Routes 101-103 share.</summary>
    static bool Petalburg(MapGrid g) =>
        General(g) && g.Data.Sym.TryGetValue("gTileset_Petalburg", out var a) && g.SecondaryTileset == a;

    static bool IsTreeId(int mt, bool petalburg) =>
        mt < G.MetatilesInPrimary ? TreeTiles.Contains(mt) : petalburg && PetalburgTreeTiles.Contains(mt);

    /// <summary>True if (x, y) is drawn as part of a tree (so a view shouldn't draw a wall there).</summary>
    public static bool IsTreeTile(MapGrid g, int x, int y) => General(g) && IsTreeId(g.DrawnMetatileAt(x, y), Petalburg(g));

    public static bool IsFlowerTile(MapGrid g, int x, int y) => General(g) && g.DrawnMetatileAt(x, y) == Flowers;

    /// <summary>True if (x, y) is a sign, which a view dresses rather than drawing a wall.</summary>
    public static bool IsSignTile(MapGrid g, int x, int y) => General(g) && g.DrawnMetatileAt(x, y) == Sign;

    /// <summary>True if (x, y) is plain short grass, the General tileset's ground. Other
    /// tilesets (indoor maps) use the same metatile id for something else.</summary>
    public static bool IsPlainGrass(MapGrid g, int x, int y) => General(g) && g.DrawnMetatileAt(x, y) == PlainGrass;

    /// <summary>True if (x, y) is a clipped hedge of the Petalburg tileset.</summary>
    public static bool IsHedgeTile(MapGrid g, int x, int y) =>
        Petalburg(g) && g.DefinedAt(x, y) && HedgeTiles.Contains(g.MetatileAt(x, y));

    /// <summary>True if (x, y) is sand: the dirt paths between the buildings.</summary>
    public static bool IsPathTile(MapGrid g, int x, int y)
    {
        if (!General(g) || !g.DefinedAt(x, y)) return false;
        int mt = g.MetatileAt(x, y);
        return mt < G.MetatilesInPrimary ? PathTiles.Contains(mt) : PetalburgPathTiles.Contains(mt) && Petalburg(g);
    }

    /// <summary>True if (x, y) is a vegetable bed (a view dresses it rather than drawing a wall).</summary>
    public static bool IsPlanterTile(MapGrid g, int x, int y) => General(g) && g.DefinedAt(x, y) && g.MetatileAt(x, y) == Planter;

    /// <summary>True if (x, y) is either half of a gym's roadside sign.</summary>
    public static bool IsGymSignTile(MapGrid g, int x, int y) =>
        General(g) && g.DefinedAt(x, y) && g.MetatileAt(x, y) is GymSignTop or GymSignBottom;

    /// <summary>All features in the map buffer (the map plus the 7-tile margin of connected
    /// maps) and, outside it, in the border block the game draws there, out to
    /// <paramref name="margin"/> tiles beyond the buffer. Map coordinates.</summary>
    public static List<MapFeature> Find(MapGrid g, int margin = 0)
    {
        var outp = new List<MapFeature>();
        bool general = General(g), petalburg = Petalburg(g);
        int O = G.MapOffset;
        if (general)
            for (int by = 0; by < g.Height; by++)
            for (int bx = 0; bx < g.Width; bx++)
            {
                int first = g.Metatile(bx, by);
                if (first == HouseDoorRight[0, 0] && bx + HouseSize <= g.Width && by + HouseSize <= g.Height)
                {
                    bool right = Matches(g, bx, by, HouseDoorRight);
                    if (right || Matches(g, bx, by, HouseDoorLeft))
                    {
                        outp.Add(new MapFeature(FeatureKind.House, bx - O, by - O, Mirrored: !right));
                        continue;
                    }
                }
                foreach (var (kind, block) in FixedBuildings)
                    if (first == block[0, 0] && Matches(g, bx, by, block))
                        outp.Add(new MapFeature(FeatureKind.Building, bx - O, by - O, Model: kind.Model));
                if (first == HouseRidgeL && PlainHouse(g, bx, by) is var (house, mirrored))
                    outp.Add(new MapFeature(FeatureKind.Building, bx - O, by - O, mirrored, house.Model));
            }
        for (int by = -margin; by < g.Height + margin; by++)
        for (int bx = -margin; bx < g.Width + margin; bx++)
        {
            int x = bx - O, y = by - O;
            int mt = g.DrawnMetatile(bx, by);
            if (general)
            {
                int right = g.DrawnMetatile(bx + 1, by);
                if (IsTrunkLeft(mt, petalburg) && IsTrunkRight(right, petalburg))
                {
                    outp.Add(new MapFeature(FeatureKind.Tree, x, y));
                    continue;
                }
                if (mt == Flowers) { outp.Add(new MapFeature(FeatureKind.Flowers, x, y)); continue; }
                if (mt == Sign) { outp.Add(new MapFeature(FeatureKind.Sign, x, y)); continue; }
                if (g.Defined(bx, by))
                {
                    if (mt == Planter) { outp.Add(new MapFeature(FeatureKind.Planter, x, y)); continue; }
                    if (mt == GymSignBottom && g.Metatile(bx, by - 1) == GymSignTop)
                    {
                        outp.Add(new MapFeature(FeatureKind.GymSign, x, y));
                        continue;
                    }
                    if (petalburg && HedgeTiles.Contains(mt)) { outp.Add(new MapFeature(FeatureKind.Hedge, x, y)); continue; }
                }
            }
            if (g.Defined(bx, by) && g.Collision(bx, by) == 0 && IsGrass(g.Data, g.BehaviorAt(bx, by)))
                outp.Add(new MapFeature(FeatureKind.TallGrass, x, y));
        }
        return outp;
    }

    static bool IsTrunkLeft(int mt, bool petalburg) =>
        mt < G.MetatilesInPrimary ? TrunkLeft.Contains(mt) : petalburg && PetalburgTrunkLeft.Contains(mt);

    static bool IsTrunkRight(int mt, bool petalburg) =>
        mt < G.MetatilesInPrimary ? TrunkRight.Contains(mt) : petalburg && PetalburgTrunkRight.Contains(mt);

    /// <summary>The building a feature stands for, or null if it isn't a <see cref="FeatureKind.Building"/>.</summary>
    public static BuildingKind? BuildingOf(MapFeature f) =>
        f.Kind == FeatureKind.Building ? Buildings.FirstOrDefault(b => b.Model == f.Model) : null;
}
