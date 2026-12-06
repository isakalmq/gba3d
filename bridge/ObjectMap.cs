// The objects standing on the live map (trees, signs, flower beds, buildings), found from the
// tiles they are drawn with, and where each one stands.
//
// The GBA builds an object out of many 8x8 tiles over several metatiles, in two layers (a
// roof's edge is drawn over grass, a tree's canopy tip over the tile above it). The tile table
// (TileClasses) says which object each tile of each layer is part of; here they are combined:
// - touching tiles of one category make one object, and its kind is the one most of its tiles
//   name: the Pokémon Center and the Mart share their walls and doors, and only the rest of
//   their tiles tell them apart;
// - kinds that come in touching runs (a forest, a flower bed, tall grass) are split into units:
//   one per anchor (a tree's root, the left half of its trunk), or one per tile;
// - where an object stands (its footprint) comes from the map's collision: the tiles of it the
//   player can't walk on. A house's roof row is walked behind, so it isn't; nor is a tile the
//   object is only drawn on in the top layer, over another object's bottom layer: the Mart's
//   roof corner drawn over a tree is blocked by the tree.
using System;
using System.Collections.Generic;
using System.Linq;

namespace Emerald.Bridge;

/// <summary>A rectangle of tiles, map coordinates; Right and Bottom are exclusive.</summary>
public readonly record struct TileRect(int X, int Y, int Width, int Height)
{
    public int Right => X + Width;
    public int Bottom => Y + Height;

    public static TileRect Around(IEnumerable<(int X, int Y)> tiles)
    {
        int x0 = int.MaxValue, y0 = int.MaxValue, x1 = int.MinValue, y1 = int.MinValue;
        foreach (var (x, y) in tiles)
        {
            x0 = Math.Min(x0, x); y0 = Math.Min(y0, y); x1 = Math.Max(x1, x); y1 = Math.Max(y1, y);
        }
        return x0 > x1 ? default : new TileRect(x0, y0, x1 - x0 + 1, y1 - y0 + 1);
    }
}

/// <summary>An object on the map. <paramref name="Tiles"/> are the tiles any part of it is drawn
/// on; <paramref name="Footprint"/> the ones it stands on (blocked, drawn in the bottom layer; all
/// of its tiles for things you walk through, like flowers). <paramref name="Roles"/> are the
/// half-tiles (map coordinates times two) of its parts that have a role, such as its door.
/// <paramref name="Anchor"/> is the tile that marked a unit (a tree's root, its left trunk tile).</summary>
public sealed record MapObject(string Kind, string Category, IReadOnlyList<(int X, int Y)> Tiles,
                               IReadOnlyList<(int X, int Y)> Footprint,
                               IReadOnlyDictionary<string, IReadOnlyList<(int X, int Y)>> Roles,
                               (int X, int Y)? Anchor)
{
    public TileRect Bounds => TileRect.Around(Tiles);
    public TileRect FootprintBounds => TileRect.Around(Footprint);

    public IReadOnlyList<(int X, int Y)> Role(string role) =>
        Roles.TryGetValue(role, out var r) ? r : Array.Empty<(int, int)>();
}

public sealed class ObjectMap
{
    public IReadOnlyList<MapObject> Objects { get; }

    ObjectMap(List<MapObject> objects) => Objects = objects;

    /// <summary>The objects in the map buffer and in the border block out to
    /// <paramref name="margin"/> tiles beyond it, map coordinates. None where the map's tilesets
    /// have no object labels.</summary>
    public static ObjectMap Build(MapGrid g, int margin = 0)
    {
        var d = g.Data;
        var tiles = d.Tiles;
        string? primary = d.TilesetName(g.PrimaryTileset), secondary = d.TilesetName(g.SecondaryTileset);
        int O = G.MapOffset;
        int x0 = -O - margin, y0 = -O - margin, w = g.Width + 2 * margin, h = g.Height + 2 * margin;
        int W = 2 * w, H = 2 * h;
        // per half-tile: the labels on it, with their layer
        var cells = new List<(ObjectLabel label, int layer)>?[W * H];
        for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++)
        {
            int mt = g.DrawnMetatileAt(x0 + x, y0 + y);
            for (int layer = 0; layer < 2; layer++)
            for (int q = 0; q < 4; q++)
                if (tiles.Object(primary, secondary, mt, layer, q) is { } l)
                    (cells[(2 * y + (q >> 1)) * W + 2 * x + (q & 1)] ??= new()).Add((l, layer));
        }
        (int, int) TileOf(int k) => (x0 + k % W / 2, y0 + k / W / 2);
        (int, int) HalfOf(int k) => (2 * x0 + k % W, 2 * y0 + k / W);

        var found = new List<MapObject>();
        var categories = cells.Where(c => c != null).SelectMany(c => c!).Select(c => tiles.Category(c.label.Kind))
            .Distinct().OrderBy(c => c, StringComparer.Ordinal).ToList();
        foreach (var cat in categories)
        {
            IEnumerable<(ObjectLabel label, int layer)> Mine(int k) =>
                cells[k]?.Where(c => tiles.Category(c.label.Kind) == cat) ?? Enumerable.Empty<(ObjectLabel, int)>();
            var seen = new bool[W * H];
            for (int start = 0; start < W * H; start++)
            {
                if (seen[start] || !Mine(start).Any()) continue;
                // the touching half-tiles of this category
                var region = new List<int>();
                var stack = new Stack<int>();
                seen[start] = true;
                stack.Push(start);
                while (stack.Count > 0)
                {
                    int k = stack.Pop(), cx = k % W, cy = k / W;
                    region.Add(k);
                    foreach (var (dx, dy) in Neighbours)
                    {
                        int nx = cx + dx, ny = cy + dy, n = ny * W + nx;
                        if (nx < 0 || ny < 0 || nx >= W || ny >= H || seen[n] || !Mine(n).Any()) continue;
                        seen[n] = true;
                        stack.Push(n);
                    }
                }
                // only in the top layer on this tile, over another object's bottom layer?
                bool UnderAnother((int X, int Y) t)
                {
                    var ks = new[] { 0, 1, W, W + 1 }.Select(o => (2 * (t.Y - y0)) * W + 2 * (t.X - x0) + o).ToList();
                    return !ks.Any(k => Mine(k).Any(c => c.layer == 0)) &&
                           ks.Any(k => cells[k]?.Any(c => c.layer == 0 && tiles.Category(c.label.Kind) != cat) == true);
                }
                foreach (var (unit, anchor) in Split(region, tiles.Kinds.GetValueOrDefault(cat), Mine, TileOf))
                    found.Add(Make(unit, anchor, cat, Mine, TileOf, HalfOf, t => g.CollisionAt(t.X, t.Y) != 0 && !UnderAnother(t)));
            }
        }
        return new ObjectMap(found);
    }

    /// <summary>A region split into units: one per anchor tile (in reading order, each claiming
    /// the unit's tiles around it, but not another unit's anchor: half a tree of the border
    /// block next to a tree of the map), or one per tile with no anchor; the whole region for
    /// kinds without a unit. Pieces of the region no unit claims (a canopy's tip whose tree is
    /// out of view) are left out.</summary>
    static IEnumerable<(List<int> cells, (int, int)? anchor)> Split(List<int> region, ObjectKind? kind,
        Func<int, IEnumerable<(ObjectLabel label, int layer)>> mine, Func<int, (int X, int Y)> tileOf)
    {
        if (kind?.Unit is not { } unit)
        {
            yield return (region, null);
            yield break;
        }
        var byTile = region.GroupBy(tileOf).ToDictionary(t => t.Key, t => t.ToList());
        var anchors = byTile.Keys
            .Where(t => kind.Anchor == null || byTile[t].Any(k => mine(k).Any(c => c.label.Role == kind.Anchor)))
            .OrderBy(t => t.Y).ThenBy(t => t.X).ToList();
        var isAnchor = anchors.ToHashSet();
        var claimed = new HashSet<(int, int)>();
        foreach (var a in anchors)
        {
            if (claimed.Contains(a)) continue;
            var cellsOf = new List<int>();
            for (int j = 0; j < unit.H; j++)
            for (int i = 0; i < unit.W; i++)
            {
                var t = (a.X - kind.AnchorAt.X + i, a.Y - kind.AnchorAt.Y + j);
                if (t != a && isAnchor.Contains(t)) continue;
                if (byTile.TryGetValue(t, out var ks) && claimed.Add(t)) cellsOf.AddRange(ks);
            }
            yield return (cellsOf, a);
        }
    }

    static MapObject Make(List<int> unit, (int, int)? anchor, string cat,
        Func<int, IEnumerable<(ObjectLabel label, int layer)>> mine, Func<int, (int X, int Y)> tileOf,
        Func<int, (int X, int Y)> halfOf, Func<(int X, int Y), bool> standsOn)
    {
        // the kind most of its tiles name (shared tiles name only the category)
        var votes = unit.SelectMany(mine).Select(c => c.label.Kind).Where(k => k != cat)
            .GroupBy(k => k).OrderByDescending(v => v.Count()).ThenBy(v => v.Key, StringComparer.Ordinal).FirstOrDefault();
        var tiles = unit.Select(tileOf).Distinct().OrderBy(t => t.Y).ThenBy(t => t.X).ToList();
        var footprint = tiles.Where(standsOn).ToList();
        var roles = unit.SelectMany(k => mine(k).Where(c => c.label.Role != null).Select(c => (c.label.Role!, k)))
            .GroupBy(r => r.Item1)
            .ToDictionary(r => r.Key, r => (IReadOnlyList<(int, int)>)r.Select(x => halfOf(x.k)).Distinct().ToList());
        return new MapObject(votes?.Key ?? cat, cat, tiles, footprint.Count > 0 ? footprint : tiles, roles, anchor);
    }

    static readonly (int, int)[] Neighbours = { (0, 1), (0, -1), (-1, 0), (1, 0) };
}
