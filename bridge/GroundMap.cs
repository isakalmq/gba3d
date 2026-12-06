// The ground of the live map at half-tile resolution: each map tile is a 16x16 metatile of four
// 8x8 GBA tiles, and each of those has its own ground (TileClasses). So a path's edge, or the
// dirt in front of a door, lands where the game draws it rather than on whole tiles.
//
// Built from MapGrid (the map buffer, and the border block beyond it) and the map's two
// tilesets. Two things are decided here rather than by the tile table:
// - water comes from the metatile behavior (surfable), which every tileset sets, so water is
//   water even in a tileset whose tiles aren't classified;
// - ground hidden under something standing on it (GroundKind.Covered: a building's walls)
//   takes the ground most of its edge shows, so a model standing there has ground to meet.
using System;
using System.Collections.Generic;

namespace Emerald.Bridge;

public sealed class GroundMap
{
    readonly GroundKind[] _cells;

    /// <summary>The first tile covered, in map coordinates (negative: the buffer's margin and
    /// the border beyond it).</summary>
    public int X0 { get; }
    public int Y0 { get; }
    /// <summary>Size in tiles; the grid is twice that in half-tiles.</summary>
    public int Width { get; }
    public int Height { get; }
    /// <summary>True if the map's tilesets have ground classes (indoor maps don't yet); if not,
    /// everything but water is Unknown and a view draws its plain floor.</summary>
    public bool Classified { get; }

    GroundMap(int x0, int y0, int w, int h, bool classified)
    {
        X0 = x0; Y0 = y0; Width = w; Height = h; Classified = classified;
        _cells = new GroundKind[w * h * 4];
    }

    /// <summary>The ground at half-tile (hx, hy): tile (hx >> 1, hy >> 1) in map coordinates
    /// (floor division), quadrant (hx &amp; 1, hy &amp; 1). Unknown outside the grid.</summary>
    public GroundKind AtHalf(int hx, int hy)
    {
        int i = hx - 2 * X0, j = hy - 2 * Y0;
        return i >= 0 && j >= 0 && i < 2 * Width && j < 2 * Height ? _cells[j * 2 * Width + i] : GroundKind.Unknown;
    }

    /// <summary>The ground of quadrant <paramref name="q"/> (0 top-left, 1 top-right, 2 bottom-left,
    /// 3 bottom-right) of map tile (x, y).</summary>
    public GroundKind At(int x, int y, int q) => AtHalf(2 * x + (q & 1), 2 * y + (q >> 1));

    /// <summary>The ground of most of tile (x, y): the commonest kind among its quadrants
    /// (of a tie, the one that got there first).</summary>
    public GroundKind Main(int x, int y)
    {
        Span<int> n = stackalloc int[16];
        GroundKind best = At(x, y, 0);
        for (int q = 0; q < 4; q++)
            if (++n[(int)At(x, y, q)] > n[(int)best]) best = At(x, y, q);
        return best;
    }

    void Set(int hx, int hy, GroundKind k) => _cells[(hy - 2 * Y0) * 2 * Width + hx - 2 * X0] = k;

    /// <summary>The ground of the map buffer (the map and the margin of connected maps around
    /// it) and of the border block out to <paramref name="margin"/> tiles beyond it.</summary>
    public static GroundMap Build(MapGrid g, int margin = 0)
    {
        var d = g.Data;
        string? primary = d.TilesetName(g.PrimaryTileset), secondary = d.TilesetName(g.SecondaryTileset);
        var tiles = d.Tiles;
        int O = G.MapOffset;
        var gm = new GroundMap(-O - margin, -O - margin, g.Width + 2 * margin, g.Height + 2 * margin,
                               tiles.HasGround(primary) || tiles.HasGround(secondary));
        for (int y = gm.Y0; y < gm.Y0 + gm.Height; y++)
        for (int x = gm.X0; x < gm.X0 + gm.Width; x++)
        {
            int mt = g.DrawnMetatileAt(x, y);
            bool water = g.DefinedAt(x, y) && d.Surfable.Contains(g.BehaviorAtMap(x, y));
            for (int q = 0; q < 4; q++)
                gm.Set(2 * x + (q & 1), 2 * y + (q >> 1), water ? GroundKind.Water : tiles.Ground(primary, secondary, mt, q));
        }
        gm.FillCovered();
        return gm;
    }

    /// <summary>Each connected area of Covered half-tiles (a house, a sign) takes the ground
    /// most of the half-tiles on its edge show, its own metatiles' ground included (a roof's
    /// corner drawn over grass): a house on grass with a doorstep of dirt stands on grass. Of a
    /// tie, the first kind in GroundKind's order. An area with no ground around stays Covered.</summary>
    void FillCovered()
    {
        int w = 2 * Width, h = 2 * Height;
        var seen = new bool[_cells.Length];
        var area = new List<int>();
        var stack = new Stack<int>();
        Span<int> edge = stackalloc int[16];
        for (int start = 0; start < _cells.Length; start++)
        {
            if (_cells[start] != GroundKind.Covered || seen[start]) continue;
            area.Clear();
            edge.Clear();
            seen[start] = true;
            stack.Push(start);
            while (stack.Count > 0)
            {
                int i = stack.Pop(), x = i % w, y = i / w;
                area.Add(i);
                foreach (var (dx, dy) in Neighbours)
                {
                    int nx = x + dx, ny = y + dy;
                    if (nx < 0 || ny < 0 || nx >= w || ny >= h) continue;
                    int n = ny * w + nx;
                    if (_cells[n] == GroundKind.Covered)
                    {
                        if (!seen[n]) { seen[n] = true; stack.Push(n); }
                    }
                    else if (_cells[n] != GroundKind.Unknown) edge[(int)_cells[n]]++;
                }
            }
            int best = 0;
            for (int k = 1; k < edge.Length; k++)
                if (edge[k] > edge[best]) best = k;
            if (edge[best] == 0) continue;
            foreach (int i in area) _cells[i] = (GroundKind)best;
        }
    }

    static readonly (int, int)[] Neighbours = { (0, 1), (0, -1), (-1, 0), (1, 0) };
}
