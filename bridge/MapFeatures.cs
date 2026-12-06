// What stands on the map, in terms a 3D view can dress: trees, flowers, signs, tall grass,
// buildings (Littleroot's two houses and Professor Birch's lab, Oldale's houses, and the
// Pokémon Center and Poké Mart every town has), and ledges (Ledges.cs).
//
// The objects themselves come from the tile classifier's object layer (ObjectMap: which object
// each 8x8 tile is part of, grouped into objects, each standing on its blocked tiles). This
// turns them into the features the views know models for; FeatureNames is the Emerald part
// of that (which object kind is which feature). Tall grass comes from the metatile behavior
// instead (MB_*GRASS with encounters), so it works in any tileset, and ledges from the jump
// behaviors (Ledges.cs).
using System.Collections.Generic;
using System.Linq;

namespace Emerald.Bridge;

public enum FeatureKind { Tree, ForestTree, Flowers, Sign, TallGrass, House, Lab, PokemonCenter, Mart, OldaleHouse, Ledge }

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

public static class MapFeatures
{
    /// <summary>The feature each kind of object (tools/tile_classes/bpee.json) is dressed as.</summary>
    static readonly Dictionary<string, FeatureKind> FeatureNames = new()
    {
        ["tree"] = FeatureKind.Tree, ["flowers"] = FeatureKind.Flowers, ["sign"] = FeatureKind.Sign,
        ["littleroot_house"] = FeatureKind.House, ["lab"] = FeatureKind.Lab,
        ["pokemon_center"] = FeatureKind.PokemonCenter, ["mart"] = FeatureKind.Mart,
        ["oldale_house"] = FeatureKind.OldaleHouse, ["forest"] = FeatureKind.ForestTree,
    };

    /// <summary>True for the kinds that are a building's block (placed as one model).</summary>
    public static bool IsBuilding(FeatureKind kind) =>
        kind is FeatureKind.House or FeatureKind.Lab or FeatureKind.PokemonCenter or FeatureKind.Mart or FeatureKind.OldaleHouse;

    /// <summary>The tiles a feature covers from its anchor: a building's block (its object kind's
    /// size), else one tile.</summary>
    public static (int Width, int Height) BlockSize(FeatureKind kind)
    {
        foreach (var (name, f) in FeatureNames)
            if (f == kind && EmeraldData.Load().Tiles.Kinds.TryGetValue(name, out var k) && k.Size is { } size)
                return size;
        return (1, 1);
    }

    /// <summary>Tall/long grass (encounter tiles that aren't water or cave floor).</summary>
    public static bool IsGrass(EmeraldData d, int behavior) =>
        d.Encounter.Contains(behavior) && !d.Surfable.Contains(behavior) &&
        d.MbNames.TryGetValue(behavior, out var n) && n.Contains("GRASS");

    /// <summary>True if any 8x8 tile drawn at (x, y), in either layer, is part of an object of
    /// <paramref name="category"/> (a kind or a category such as "building").</summary>
    public static bool HasObject(MapGrid g, int x, int y, string category)
    {
        var d = g.Data;
        string? p = d.TilesetName(g.PrimaryTileset), s = d.TilesetName(g.SecondaryTileset);
        int mt = g.DrawnMetatileAt(x, y);
        for (int n = 0; n < 8; n++)
            if (d.Tiles.Object(p, s, mt, n >> 2, n & 3) is { } l && (l.Kind == category || d.Tiles.Category(l.Kind) == category))
                return true;
        return false;
    }

    /// <summary>True if (x, y) is drawn as part of a tree, a canopy's tip included, or of a
    /// forest (so a view shouldn't draw a wall there).</summary>
    public static bool IsTreeTile(MapGrid g, int x, int y) => HasObject(g, x, y, "tree") || HasObject(g, x, y, "forest");

    public static bool IsFlowerTile(MapGrid g, int x, int y) => HasObject(g, x, y, "flowers");

    /// <summary>True if (x, y) is a sign, which a view dresses rather than drawing a wall.</summary>
    public static bool IsSignTile(MapGrid g, int x, int y) => HasObject(g, x, y, "sign");

    /// <summary>True if (x, y) is plain short grass: grass ground with nothing on it. False
    /// where the tilesets aren't classified (indoor maps).</summary>
    public static bool IsPlainGrass(MapGrid g, int x, int y)
    {
        var d = g.Data;
        string? p = d.TilesetName(g.PrimaryTileset), s = d.TilesetName(g.SecondaryTileset);
        int mt = g.DrawnMetatileAt(x, y);
        for (int n = 0; n < 8; n++)
            if (d.Tiles.Object(p, s, mt, n >> 2, n & 3) != null) return false;
        for (int q = 0; q < 4; q++)
            if (d.Tiles.Ground(p, s, mt, q) != GroundKind.Grass) return false;
        return true;
    }

    /// <summary>All features in the map buffer (the map plus the 7-tile margin of connected
    /// maps) and, outside it, in the border block the game draws there, out to
    /// <paramref name="margin"/> tiles beyond the buffer. Map coordinates.</summary>
    public static List<MapFeature> Find(MapGrid g, int margin = 0)
    {
        var outp = new List<MapFeature>();
        foreach (var o in ObjectMap.Build(g, margin).Objects)
        {
            if (!FeatureNames.TryGetValue(o.Kind, out var kind)) continue;
            if (IsBuilding(kind))
            {
                // stand the block on its footprint (the walls): the roof rows above it are walked behind
                var (bw, bh) = BlockSize(kind);
                var fp = o.FootprintBounds;
                if (fp.Width != bw) continue;   // not a whole building (a stray roof tile)
                var door = o.Role("door");
                bool mirrored = door.Count > 0 && door.Average(h => h.X / 2.0) < fp.X + (bw - 1) / 2.0;
                outp.Add(new MapFeature(kind, fp.X, fp.Bottom - bh, kind == FeatureKind.House && mirrored));
            }
            else if (kind == FeatureKind.Tree)
            {
                if (o.Anchor is { } a) outp.Add(new MapFeature(kind, a.X, a.Y));   // its left trunk tile
            }
            else
                foreach (var (x, y) in o.Footprint) outp.Add(new MapFeature(kind, x, y));
        }
        int O = G.MapOffset;
        for (int by = -margin; by < g.Height + margin; by++)
        for (int bx = -margin; bx < g.Width + margin; bx++)
            if (g.Defined(bx, by) && g.Collision(bx, by) == 0 && IsGrass(g.Data, g.BehaviorAt(bx, by)))
                outp.Add(new MapFeature(FeatureKind.TallGrass, bx - O, by - O));
        outp.AddRange(Ledges.Find(g));
        return outp;
    }
}
