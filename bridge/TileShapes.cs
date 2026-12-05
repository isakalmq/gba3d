// Which metatiles draw cliffs, and on which side the higher ground lies: the table MapShape
// works heights out from. Per game data (data/shapes_<game>.json, written by
// tools/gen_tile_shapes.py), keyed by tileset; the tileset symbols in the game's data turn the
// names into the ROM addresses a MapGrid carries.
using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;

namespace Emerald.Bridge;

public enum ShapeKind : byte
{
    /// <summary>Not a cliff: ground, water, trees, buildings… (most tiles).</summary>
    None,
    /// <summary>A cliff's vertical rock face. On the GBA a face drawn k rows deep stands about k
    /// tiles high.</summary>
    Face,
    /// <summary>The rounded top edge of a plateau where it meets lower ground (its back or sides,
    /// which the GBA's view hardly shows).</summary>
    Rim,
    /// <summary>A plateau's rock surface.</summary>
    Top,
    /// <summary>Stairs up a cliff: walkable, from the low side to the high side.</summary>
    Stairs,
}

/// <summary>Compass directions as flags: where a cliff tile's higher ground lies.</summary>
[Flags]
public enum Dirs : byte { None = 0, N = 1, E = 2, S = 4, W = 8 }

public readonly record struct TileShape(ShapeKind Kind, Dirs Up)
{
    public static readonly TileShape Ground = new(ShapeKind.None, Dirs.None);

    /// <summary>"face N", "rim SE", "top", "stairs N".</summary>
    public static TileShape Parse(string s)
    {
        var parts = s.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        var kind = parts[0] switch
        {
            "face" => ShapeKind.Face, "rim" => ShapeKind.Rim, "top" => ShapeKind.Top, "stairs" => ShapeKind.Stairs,
            _ => throw new FormatException($"tile shape '{s}'"),
        };
        var up = Dirs.None;
        if (parts.Length > 1)
            foreach (char c in parts[1])
                up |= c switch { 'N' => Dirs.N, 'E' => Dirs.E, 'S' => Dirs.S, 'W' => Dirs.W, _ => throw new FormatException($"tile shape '{s}'") };
        return new TileShape(kind, up);
    }
}

public sealed class TileShapes
{
    readonly Dictionary<uint, Dictionary<int, TileShape>> _byTileset = new();

    public static readonly TileShapes Empty = new();

    TileShapes() { }

    /// <summary>The table for a game: data/shapes_<code>.json, embedded in this assembly. Tilesets
    /// the game's data has no symbol for are skipped.</summary>
    public static TileShapes For(EmeraldData d)
    {
        using var s = typeof(TileShapes).Assembly.GetManifestResourceStream($"shapes_{d.GameCode.ToLowerInvariant()}.json");
        return s == null ? Empty : Parse(s, d.Sym);
    }

    public static TileShapes Parse(Stream json, IReadOnlyDictionary<string, uint> symbols)
    {
        using var doc = JsonDocument.Parse(json);
        var t = new TileShapes();
        foreach (var ts in doc.RootElement.GetProperty("tilesets").EnumerateObject())
        {
            if (!symbols.TryGetValue(ts.Name, out var addr)) continue;
            var tiles = t._byTileset[addr] = new Dictionary<int, TileShape>();
            foreach (var e in ts.Value.EnumerateObject())
                tiles[Convert.ToInt32(e.Name, 16)] = TileShape.Parse(e.Value.GetString()!);
        }
        return t;
    }

    /// <summary>The shape of a metatile id as the map draws it: ids below 512 are the primary
    /// tileset's, the rest the secondary's.</summary>
    public TileShape Get(MapGrid g, int metatile)
    {
        uint ts = metatile < G.MetatilesInPrimary ? g.PrimaryTileset : g.SecondaryTileset;
        return _byTileset.TryGetValue(ts, out var tiles) && tiles.TryGetValue(metatile, out var s) ? s : TileShape.Ground;
    }
}
