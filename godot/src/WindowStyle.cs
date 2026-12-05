// How the client draws the game's windows (the dialogue box, yes/no and other menus): a
// style per frame, and which window kind uses which. The styles are data from each game
// (assets/ui/windows_<game code>.json, written by tools/gen_window_styles.py from the
// game's own frame graphics), because games differ in their frames and in what the
// player's FRAME option changes: Emerald styles its menus with it but keeps one dialogue
// box; other games style the dialogue box too.
using System;
using System.Collections.Generic;
using System.Text.Json;
using System.Text.Json.Serialization;
using Godot;

namespace Gba3d;

public enum WindowKind { Dialogue, Menu }

/// <summary>One frame's look: coloured bands from the outside in (widths in GBA pixels, on
/// the left/right edges and on the top/bottom edges), the page inside, and the text colours.</summary>
public sealed class WindowStyle
{
    public sealed record Band(Color Color, float Side, float Top);

    public required string Name { get; init; }
    public required IReadOnlyList<Band> Bands { get; init; }
    public Color Page { get; init; }
    public Color Ink { get; init; }
    public Color Shadow { get; init; }
    /// <summary>The "more text" arrow at a page prompt: its fill and outline.</summary>
    public Color Arrow { get; init; }
    public Color ArrowOutline { get; init; }

    /// <summary>The frame's thickness in GBA pixels (left/right, top/bottom).</summary>
    public Vector2 Thickness
    {
        get
        {
            var t = Vector2.Zero;
            foreach (var b in Bands) t += new Vector2(b.Side, b.Top);
            return t;
        }
    }

    /// <summary>Fallback when a game has no style file: a plain dark frame.</summary>
    public static WindowStyle Plain { get; } = new()
    {
        Name = "plain",
        Bands = new[] { new Band(new Color("39414f"), 2, 2), new Band(new Color("d8dce0"), 1, 1) },
        Page = new Color("fbfbf8"), Ink = new Color("3b3d45"), Shadow = new Color("d5d5cd"), Arrow = new Color("e00808"), ArrowOutline = new Color("3b3d45"),
    };

    /// <summary>Paint the frame and page into <paramref name="r"/>, <paramref name="px"/> screen
    /// pixels per GBA pixel. The bands are smooth rounded rectangles, not the GBA's tiles.</summary>
    public void Draw(CanvasItem ci, Rect2 r, float px)
    {
        const float Radius = 4.5f;      // outer corner radius, in GBA pixels
        var shadow = Box(new Color(0, 0, 0, 0.3f), Radius * px);
        shadow.ShadowColor = new Color(0, 0, 0, 0.3f);
        shadow.ShadowSize = Mathf.RoundToInt(px * 4);
        shadow.ShadowOffset = new Vector2(0, px * 1.5f);
        shadow.BgColor = Colors.Transparent;
        ci.DrawStyleBox(shadow, r);
        var inset = Vector2.Zero;
        foreach (var b in Bands)
        {
            ci.DrawStyleBox(Box(b.Color, Mathf.Max(1f, Radius - Mathf.Min(inset.X, inset.Y)) * px), Inset(r, inset * px));
            inset += new Vector2(b.Side, b.Top);
        }
        ci.DrawStyleBox(Box(Page, Mathf.Max(1f, Radius - Mathf.Min(inset.X, inset.Y)) * px), Inset(r, inset * px));
    }

    static Rect2 Inset(Rect2 r, Vector2 d) => new(r.Position + d, r.Size - 2 * d);

    static StyleBoxFlat Box(Color c, float radius)
    {
        var sb = new StyleBoxFlat { BgColor = c, AntiAliasing = true, AntiAliasingSize = 0.6f };
        sb.SetCornerRadiusAll(Mathf.RoundToInt(radius));
        return sb;
    }
}

/// <summary>A game's window styles and which kind of window uses which.</summary>
public sealed class WindowStyles
{
    readonly Dictionary<string, WindowStyle> _styles = new();
    readonly Dictionary<WindowKind, string> _rule = new();

    /// <summary>GBA pixels per line of text in a window (the client sizes frames from it).</summary>
    public float LinePx { get; private set; } = 16;
    public int Frames { get; private set; }

    /// <summary>The style a window of <paramref name="kind"/> has when the player's frame
    /// option is <paramref name="frame"/> (Snapshot.WindowFrame, from 0).</summary>
    public WindowStyle For(WindowKind kind, int frame)
    {
        var rule = _rule.GetValueOrDefault(kind, "frame");
        var name = rule == "frame" ? $"frame_{Math.Clamp(frame, 0, Math.Max(0, Frames - 1)) + 1}" : rule;
        return _styles.GetValueOrDefault(name) ?? WindowStyle.Plain;
    }

    public static WindowStyles Load(string gameCode)
    {
        var ws = new WindowStyles();
        string path = $"res://assets/ui/windows_{gameCode.ToLowerInvariant()}.json";
        if (!FileAccess.FileExists(path)) { GD.PushWarning($"no window styles for {gameCode} ({path})"); return ws; }
        try
        {
            var f = JsonSerializer.Deserialize<StyleFile>(FileAccess.GetFileAsString(path))!;
            ws.LinePx = f.LinePx;
            ws.Frames = f.Frames;
            ws._rule[WindowKind.Dialogue] = f.Dialogue;
            ws._rule[WindowKind.Menu] = f.Menus;
            foreach (var (name, s) in f.Styles)
                ws._styles[name] = new WindowStyle
                {
                    Name = name,
                    Bands = s.Bands.ConvertAll(b => new WindowStyle.Band(new Color(b.Color), b.Side, b.Top)),
                    Page = new Color(s.Page), Ink = new Color(s.Ink), Shadow = new Color(s.Shadow), Arrow = new Color(s.Arrow), ArrowOutline = new Color(s.ArrowOutline),
                };
        }
        catch (JsonException e) { GD.PushError($"{path}: {e.Message}"); }
        return ws;
    }

    sealed class StyleFile
    {
        [JsonPropertyName("line_px")] public float LinePx { get; set; } = 16;
        [JsonPropertyName("dialogue")] public string Dialogue { get; set; } = "frame";
        [JsonPropertyName("menus")] public string Menus { get; set; } = "frame";
        [JsonPropertyName("frames")] public int Frames { get; set; }
        [JsonPropertyName("styles")] public Dictionary<string, StyleJson> Styles { get; set; } = new();
    }

    sealed class StyleJson
    {
        [JsonPropertyName("bands")] public List<BandJson> Bands { get; set; } = new();
        [JsonPropertyName("page")] public string Page { get; set; } = "ffffff";
        [JsonPropertyName("ink")] public string Ink { get; set; } = "404040";
        [JsonPropertyName("shadow")] public string Shadow { get; set; } = "d0d0d0";
        [JsonPropertyName("arrow")] public string Arrow { get; set; } = "e00808";
        [JsonPropertyName("arrow_outline")] public string ArrowOutline { get; set; } = "404040";
    }

    sealed class BandJson
    {
        [JsonPropertyName("color")] public string Color { get; set; } = "000000";
        [JsonPropertyName("side")] public float Side { get; set; }
        [JsonPropertyName("top")] public float Top { get; set; }
    }
}
