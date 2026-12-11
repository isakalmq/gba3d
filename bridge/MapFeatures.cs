// What stands on the map, in terms a 3D view can dress: trees, flowers, signs, tall grass,
// buildings (Littleroot's two houses and Professor Birch's lab, Oldale's houses, and the
// Pokémon Center and Poké Mart every town has), and ledges (Ledges.cs).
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
// Buildings are matched by their whole block of metatiles (Buildings): Littleroot's 5x5 houses
// (HouseDoorRight / HouseDoorLeft) and 7x5 lab (BirchsLab) and Oldale's 4x4 house
// (OldaleHouse) are in the Petalburg secondary tileset, which Littleroot shares with Oldale,
// Petalburg and Routes 101-103; a whole-block match on a General-tileset map is specific
// enough without knowing the secondary tileset. The Pokémon Center and Mart are in the
// General tileset itself, the same in every town except the roof row and the bottom corners
// (another tileset's grass or a tree drawn over them), which match Any. These blocks are
// Emerald's; another game supplies its own table.
//
// The tables and the matching live in the native bridge (native/src/map_features.cpp).
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

namespace Emerald.Bridge;

public enum FeatureKind { Tree, Flowers, Sign, TallGrass, House, Lab, PokemonCenter, Mart, OldaleHouse, Ledge }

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
    // the same as native/src/map_features.hpp
    public const int PlainGrass = 0x001, Flowers = 0x004, Sign = 0x003;

    /// <summary>Any metatile: the roof row and corners of the Pokémon Center and Mart change
    /// from town to town (trees overhanging them, another tileset's grass), their middle doesn't.</summary>
    public const int Any = -1;

    /// <summary>The buildings Find looks for: Brendan's house in Littleroot (door in column 3 of
    /// the bottom row), May's (its mirror image), Professor Birch's lab, the Pokémon Center and
    /// Poké Mart every town has, and Oldale's houses.</summary>
    public static readonly BuildingBlock[] Buildings = LoadBuildings();

    public static readonly int[,] HouseDoorRight = Buildings[0].Block;
    public static readonly int[,] HouseDoorLeft = Buildings[1].Block;
    public const int HouseSize = 5;
    public static readonly int[,] BirchsLab = Buildings[2].Block;
    public static readonly int[,] PokemonCenter = Buildings[3].Block;
    public static readonly int[,] Mart = Buildings[4].Block;
    public static readonly int[,] OldaleHouse = Buildings[5].Block;

    static BuildingBlock[] LoadBuildings()
    {
        var outp = new BuildingBlock[(int)Native.br_building_count()];
        for (int i = 0; i < outp.Length; i++)
        {
            Native.br_building((nuint)i, out var kind, out var w, out var h, out var mirrored, out var cells);
            var raw = new int[w * h];
            Marshal.Copy(cells, raw, 0, raw.Length);
            var block = new int[h, w];
            for (int j = 0; j < h; j++)
            for (int k = 0; k < w; k++) block[j, k] = raw[j * w + k];
            outp[i] = new BuildingBlock((FeatureKind)kind, block, mirrored != 0);
        }
        return outp;
    }

    /// <summary>True for the kinds that are a building's block (placed as one model).</summary>
    public static bool IsBuilding(FeatureKind kind) => Native.br_feature_is_building((int)kind) != 0;

    /// <summary>The tiles a feature covers from its anchor: a building's block, else one tile.</summary>
    public static (int Width, int Height) BlockSize(FeatureKind kind)
    {
        Native.br_feature_block_size((int)kind, out var w, out var h);
        return (w, h);
    }

    /// <summary>Tall/long grass (encounter tiles that aren't water or cave floor).</summary>
    public static bool IsGrass(EmeraldData d, int behavior) => Native.br_feature_is_grass(d.Native, behavior) != 0;

    /// <summary>True if (x, y) is drawn as part of a tree (so a view shouldn't draw a wall there).</summary>
    public static bool IsTreeTile(MapGrid g, int x, int y) => Native.br_feature_is_tree_tile(g.Handle, x, y) != 0;

    public static bool IsFlowerTile(MapGrid g, int x, int y) => Native.br_feature_is_flower_tile(g.Handle, x, y) != 0;

    /// <summary>True if (x, y) is a sign, which a view dresses rather than drawing a wall.</summary>
    public static bool IsSignTile(MapGrid g, int x, int y) => Native.br_feature_is_sign_tile(g.Handle, x, y) != 0;

    /// <summary>True if (x, y) is plain short grass, the General tileset's ground. Other
    /// tilesets (indoor maps) use the same metatile id for something else.</summary>
    public static bool IsPlainGrass(MapGrid g, int x, int y) => Native.br_feature_is_plain_grass(g.Handle, x, y) != 0;

    /// <summary>All features in the map buffer (the map plus the 7-tile margin of connected
    /// maps) and, outside it, in the border block the game draws there, out to
    /// <paramref name="margin"/> tiles beyond the buffer. Map coordinates.</summary>
    public static List<MapFeature> Find(MapGrid g, int margin = 0) =>
        TakeFeatures(Native.br_features_find(g.Handle, margin, out var n), n);

    [StructLayout(LayoutKind.Sequential)]
    struct RawFeature
    {
        public int Kind, X, Y, Mirrored, Facing, Ledge;
    }

    internal static unsafe List<MapFeature> TakeFeatures(IntPtr p, nuint count)
    {
        Native.Check(p);
        try
        {
            var raw = new ReadOnlySpan<RawFeature>((void*)p, (int)count);
            var outp = new List<MapFeature>(raw.Length);
            foreach (var f in raw)
                outp.Add(new MapFeature((FeatureKind)f.Kind, f.X, f.Y, f.Mirrored != 0, (Dir)f.Facing, (LedgeShape)f.Ledge));
            return outp;
        }
        finally { Native.br_free(p); }
    }
}
