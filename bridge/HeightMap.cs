// How high the ground of a map is, from its height map: a text file per map layout,
// data/heights/<game>/<Layout>.txt, kept by hand (tools/heights.py seeds, checks and previews
// them; its doc string describes the format). Heights are in tiles: a ledge is 0.5 high, a full
// rock side 1. Each tile is flat at a height, or a transition rising one way (a ledge, a rock
// side, stairs, a slope) or a corner of one, whose heights come from the flat tiles at its low
// and high ends; a run of transitions shares its rise. A second grid, the deck, holds surfaces
// over the ground (a bridge).
//
// The heights are what a 3D view needs, not what the game uses: its elevations (MapGrid) are
// collision layers, the same on both sides of most cliffs. Maps without a file fall back on
// them, as the views used to.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;

namespace Emerald.Bridge;

/// <summary>Which way a transition rises: one side, or two for a corner.</summary>
[Flags]
public enum Rise : byte { None = 0, North = 1, South = 2, West = 4, East = 8 }

/// <summary>A tile of a height map: flat at <paramref name="Height"/>, or a transition rising
/// <paramref name="Rise"/>. A corner rises two ways: an outer corner has only the diagonal
/// side high, an inner one (<paramref name="Inner"/>) both sides next to it.</summary>
public readonly record struct HeightCell(float Height, Rise Rise = Rise.None, bool Inner = false)
{
    public bool IsFlat => Rise == Rise.None;
    public bool IsCorner => Rise != Rise.None && ((int)Rise & ((int)Rise - 1)) != 0;
}

/// <summary>A height map as written: tokens per tile, and the deck.</summary>
public sealed class HeightFile
{
    public int Width { get; }
    public int Height { get; }
    public HeightCell[] Cells { get; }
    /// <summary>A surface over the ground (a bridge) per tile, or null.</summary>
    public float?[]? Deck { get; }

    HeightFile(int w, int h, HeightCell[] cells, float?[]? deck) { Width = w; Height = h; Cells = cells; Deck = deck; }

    static readonly Dictionary<string, Rise> Arrows = new()
    {
        ["^"] = Rise.North, ["v"] = Rise.South, ["<"] = Rise.West, [">"] = Rise.East,
    };

    public static HeightCell ParseToken(string t)
    {
        if (Arrows.TryGetValue(t, out var r)) return new HeightCell(0, r);
        if (t.Length == 2 && "nsNS".Contains(t[0]) && "weWE".Contains(t[1]) && char.IsUpper(t[0]) == char.IsUpper(t[1]))
        {
            var rise = (char.ToLowerInvariant(t[0]) == 'n' ? Rise.North : Rise.South) |
                       (char.ToLowerInvariant(t[1]) == 'w' ? Rise.West : Rise.East);
            return new HeightCell(0, rise, char.IsUpper(t[0]));
        }
        if (float.TryParse(t, NumberStyles.Float, CultureInfo.InvariantCulture, out var h) && h * 2 == MathF.Round(h * 2))
            return new HeightCell(h);
        throw new InvalidDataException($"height map: bad token '{t}'");
    }

    public static HeightFile Parse(string text)
    {
        var grids = new List<List<string[]>> { new() };
        foreach (var raw in text.Split('\n'))
        {
            int hash = raw.IndexOf('#');
            var line = (hash < 0 ? raw : raw[..hash]).Trim();
            if (line.Length == 0) continue;
            if (line == "deck:") { grids.Add(new()); continue; }
            grids[^1].Add(line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
        }
        var rows = grids[0];
        if (rows.Count == 0 || rows.Any(r => r.Length != rows[0].Length))
            throw new InvalidDataException("height map: rows of different lengths");
        int w = rows[0].Length, h = rows.Count;
        var cells = rows.SelectMany(r => r.Select(ParseToken)).ToArray();
        float?[]? deck = null;
        if (grids.Count > 1)
        {
            var d = grids[1];
            if (d.Count != h || d.Any(r => r.Length != w)) throw new InvalidDataException("height map: the deck isn't the map's size");
            deck = d.SelectMany(r => r.Select(t => t == "." ? (float?)null : float.Parse(t, CultureInfo.InvariantCulture))).ToArray();
        }
        return new HeightFile(w, h, cells, deck);
    }

    static readonly Dictionary<string, HeightFile?> _cache = new();

    /// <summary>The embedded height map of a layout (heights/bpee/Route101.txt), or null.</summary>
    public static HeightFile? Load(string game, string layout)
    {
        string name = $"heights/{game}/{layout}.txt";
        lock (_cache)
        {
            if (_cache.TryGetValue(name, out var f)) return f;
            using var s = typeof(HeightFile).Assembly.GetManifestResourceStream(name);
            return _cache[name] = s == null ? null : Parse(new StreamReader(s).ReadToEnd());
        }
    }
}

public sealed class HeightMap
{
    /// <summary>The layout whose height map this is; null when the heights come from the
    /// game's elevations (no height map for it).</summary>
    public string? Layout { get; }
    public int Width { get; }
    public int Height { get; }
    readonly HeightCell[] _cells;
    readonly float?[]? _deck;
    /// <summary>Per transition: its run's low and high heights, and the part a..b of the rise
    /// it takes.</summary>
    readonly Dictionary<int, (float lo, float hi, float a, float b)> _spans = new();

    HeightMap(string? layout, int w, int h, HeightCell[] cells, float?[]? deck)
    {
        Layout = layout; Width = w; Height = h; _cells = cells; _deck = deck;
        Resolve();
    }

    public static HeightMap FromFile(HeightFile f, string? layout = null) => new(layout, f.Width, f.Height, f.Cells, f.Deck);

    /// <summary>The heights of the loaded map: its layout's height map when there is one of
    /// its size, else flat tiles at the game's elevations.</summary>
    public static HeightMap Build(MapGrid g)
    {
        var (w, h) = g.MapBounds;
        if (g.Data.LayoutName(g.Layout) is { } name
            && HeightFile.Load(g.Data.GameCode.ToLowerInvariant(), name) is { } f && f.Width == w && f.Height == h)
            return FromFile(f, name);
        var cells = new HeightCell[Math.Max(w, 1) * Math.Max(h, 1)];
        for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++)
            cells[y * w + x] = new HeightCell(FromElevation(g.ElevationAt(x, y)));
        return new HeightMap(null, Math.Max(w, 1), Math.Max(h, 1), cells, null);
    }

    /// <summary>A height from the game's elevation: 3 is the ground, each level half a tile,
    /// the "any level" ones (0 and 15) on the ground.</summary>
    public static float FromElevation(int elev) => elev is 0 or 15 ? 0 : (elev - 3) * 0.5f;

    int Index(int x, int y) => Math.Clamp(y, 0, Height - 1) * Width + Math.Clamp(x, 0, Width - 1);

    /// <summary>The tile at map (x, y); beyond the map, the nearest tile on its edge (the
    /// border and the strips of connected maps are drawn at the edge's height).</summary>
    public HeightCell Cell(int x, int y) => _cells[Index(x, y)];

    /// <summary>A transition's run: its low and high heights, and the part a..b of the rise
    /// this tile takes (a rock side three rows tall: 0..⅓, ⅓..⅔, ⅔..1). For a flat tile, its
    /// height twice.</summary>
    public (float Low, float High, float A, float B) Span(int x, int y)
    {
        int i = Index(x, y);
        if (_cells[i].IsFlat) return (_cells[i].Height, _cells[i].Height, 0, 1);
        return _spans.TryGetValue(i, out var s) ? s : (0, 0, 0, 1);
    }

    /// <summary>How far up a transition's rise the point (fx, fy) of its tile is, 0..1
    /// (fx, fy in 0..1 from its north-west corner).</summary>
    public static float Progress(HeightCell c, float fx, float fy)
    {
        float Along(Rise r) => r switch { Rise.North => 1 - fy, Rise.South => fy, Rise.West => 1 - fx, _ => fx };
        if (!c.IsCorner) return Along(c.Rise);
        float u = Along(c.Rise & (Rise.North | Rise.South)), v = Along(c.Rise & (Rise.West | Rise.East));
        return c.Inner ? MathF.Max(u, v) : MathF.Min(u, v);
    }

    /// <summary>The ground's height at map position (x, y) (tile (x, y) spans [x, x+1] x
    /// [y, y+1]): a flat tile's height, or across a transition its run's heights in
    /// proportion, so it goes smoothly over slopes, stairs and ledges (for people; views draw
    /// a ledge or a rock side as the step it is).</summary>
    public float At(float x, float y)
    {
        int tx = (int)MathF.Floor(x), ty = (int)MathF.Floor(y);
        var c = Cell(tx, ty);
        if (c.IsFlat) return c.Height;
        var (lo, hi, a, b) = Span(tx, ty);
        float fx = Math.Clamp(x - tx, 0, 1), fy = Math.Clamp(y - ty, 0, 1);
        if (tx < 0 || tx >= Width) fx = tx < 0 ? 0 : 1;
        if (ty < 0 || ty >= Height) fy = ty < 0 ? 0 : 1;
        return lo + (hi - lo) * (a + (b - a) * Progress(c, fx, fy));
    }

    /// <summary>The height at the middle of tile (x, y).</summary>
    public float Tile(int x, int y) => At(x + 0.5f, y + 0.5f);

    /// <summary>A surface over the ground at tile (x, y) (a bridge's deck), or null.</summary>
    public float? Deck(int x, int y) =>
        _deck == null || x < 0 || y < 0 || x >= Width || y >= Height ? null : _deck[y * Width + x];

    static (int dx, int dy) Vec(Rise r) => r switch
    {
        Rise.North => (0, -1), Rise.South => (0, 1), Rise.West => (-1, 0), Rise.East => (1, 0), _ => (0, 0),
    };

    static Rise Opposite(Rise r) => r switch
    {
        Rise.North => Rise.South, Rise.South => Rise.North, Rise.West => Rise.East, Rise.East => Rise.West, _ => Rise.None,
    };

    /// <summary>Each transition's run, as tools/heights.py resolves it: along its rise to the
    /// first flat tile each way, through transitions rising the same way (where it runs off
    /// the map's edge instead, that end is one rock level, OffMapRise, from the other); a corner takes the
    /// run beside it, else the lowest and highest flat tiles around it if they differ. Then,
    /// until nothing changes: a run whose end meets another transition (a rock face meeting
    /// one that turns, in a mountain) takes that tile's height at its middle once it is
    /// resolved, and a corner left over takes a run beside it, else the lowest and highest
    /// of the flat tiles and resolved transitions' middles around it.</summary>
    const float OffMapRise = 1f;

    void Resolve()
    {
        bool InMap(int x, int y) => x >= 0 && y >= 0 && x < Width && y < Height;
        (int n, float? h, int stop) Walk(int x, int y, Rise d, Rise rise)
        {
            var (dx, dy) = Vec(d);
            for (int n = 0; ; n++)
            {
                x += dx; y += dy;
                if (!InMap(x, y)) return (n, null, -1);
                var c = _cells[y * Width + x];
                if (c.IsFlat) return (n, c.Height, -1);
                if (c.Rise != rise) return (n, null, y * Width + x);
            }
        }
        float? Middle(int k) => _spans.TryGetValue(k, out var s) ? s.lo + (s.hi - s.lo) * (s.a + s.b) / 2 : null;
        (float, float, float, float)? Straight(int x, int y, bool late)
        {
            var c = _cells[y * Width + x];
            var (up, hi, atHi) = Walk(x, y, c.Rise, c.Rise);
            var (down, lo, atLo) = Walk(x, y, Opposite(c.Rise), c.Rise);
            if (late)
            {
                hi ??= atHi >= 0 ? Middle(atHi) : null;
                lo ??= atLo >= 0 ? Middle(atLo) : null;
            }
            // a run going off the map's edge (no flat beyond it) rises one rock level there
            if (hi == null && atHi < 0 && lo is { } l0) hi = l0 + OffMapRise;
            else if (lo == null && atLo < 0 && hi is { } h9) lo = h9 - OffMapRise;
            float n = up + down + 1;
            return hi is { } h1 && lo is { } h0 ? (h0, h1, down / n, (down + 1) / n) : null;
        }
        (float, float, float, float)? Corner(int x, int y, bool late)
        {
            var c = _cells[y * Width + x];
            foreach (var d in new[] { c.Rise & (Rise.North | Rise.South), c.Rise & (Rise.West | Rise.East) })
            {
                var other = c.Rise & ~d;
                foreach (var side in new[] { d, Opposite(d) })
                {
                    var (dx, dy) = Vec(side);
                    int k = (y + dy) * Width + x + dx;
                    if (InMap(x + dx, y + dy) && _cells[k].Rise == other && _spans.TryGetValue(k, out var s)) return s;
                }
            }
            var hs = new List<float>();
            for (int j = -1; j <= 1; j++)
            for (int i = -1; i <= 1; i++)
            {
                if ((i, j) == (0, 0) || !InMap(x + i, y + j)) continue;
                int k = (y + j) * Width + x + i;
                if (_cells[k].IsFlat) hs.Add(_cells[k].Height);
                else if (late && Middle(k) is { } m) hs.Add(m);
            }
            return hs.Count > 0 && hs.Max() > hs.Min() ? (hs.Min(), hs.Max(), 0, 1) : null;
        }
        var todo = new List<int>();
        for (int k = 0; k < _cells.Length; k++)
            if (!_cells[k].IsFlat) todo.Add(k);
        foreach (int k in todo)
            if (!_cells[k].IsCorner && Straight(k % Width, k / Width, false) is { } s) _spans[k] = s;
        foreach (int k in todo)
            if (_cells[k].IsCorner && Corner(k % Width, k / Width, false) is { } s) _spans[k] = s;
        for (bool changed = true; changed;)
        {
            changed = false;
            foreach (int k in todo)
            {
                if (_spans.ContainsKey(k)) continue;
                var s = _cells[k].IsCorner ? Corner(k % Width, k / Width, true) : Straight(k % Width, k / Width, true);
                if (s is { } sp) { _spans[k] = sp; changed = true; }
            }
        }
    }
}
