// Shared by the client's own versions of the game's windows (DialogueBox, StartMenu): the
// font, sizes that follow the stage, the window style, and drawing text, arrows and a list
// of choices with a cursor. Each window is a full-stage overlay that only takes the mouse
// inside its boxes (_HasPoint).
using System;
using System.Collections.Generic;
using Godot;

namespace Gba3d;

public partial class GameWindow : Control
{
    public GameSession Session { get; set; } = null!;

    static Font? _sharedFont;
    protected Font WindowFont => _sharedFont ??= new FontVariation
    {
        BaseFont = GD.Load<FontFile>("res://assets/fonts/Nunito.ttf"),
        VariationOpentype = new Godot.Collections.Dictionary { { TextServerManager.GetPrimaryInterface().NameToTag("wght"), 650 } },
    };

    /// <summary>The style the window is drawn in, from its <see cref="Kind"/>; DialogueBox
    /// also draws its yes/no box, a menu, in <see cref="MenuStyle"/>.</summary>
    protected WindowStyle Style = WindowStyle.Plain, MenuStyle = WindowStyle.Plain;

    /// <summary>What kind of window this is, as the game draws it: in Emerald the dialogue box
    /// has a frame of its own and menus and other windows follow the player's FRAME option.</summary>
    protected virtual WindowKind Kind => WindowKind.Menu;
    protected float FontSize, LineHeight, Px;   // Px: screen pixels per GBA pixel of frame

    public override void _Ready()
    {
        SetAnchorsPreset(LayoutPreset.FullRect);
        MouseFilter = MouseFilterEnum.Stop;
        MouseDefaultCursorShape = CursorShape.PointingHand;
        Visible = false;
    }

    protected void UpdateStyle()
    {
        Style = Session.Windows.For(Kind, Session.WindowFrame);
        MenuStyle = Session.Windows.For(WindowKind.Menu, Session.WindowFrame);
    }

    /// <summary>Runs <paramref name="draw"/> (layout or drawing) with <paramref name="style"/> as the style.</summary>
    protected void InStyle(WindowStyle style, Action draw)
    {
        var keep = Style;
        Style = style;
        try { draw(); } finally { Style = keep; }
    }

    /// <summary>Text size from the stage's height, and the line height and frame scale with it.</summary>
    protected void Measure(float fontSize = 0)
    {
        FontSize = fontSize > 0 ? fontSize : Mathf.Clamp(Size.Y * 0.042f, 17f, 30f);
        LineHeight = WindowFont.GetHeight((int)FontSize) * 1.08f;
        Px = LineHeight / Session.Windows.LinePx;
    }

    protected float Margin => Mathf.Max(12f, Size.X * 0.03f);

    protected float TextWidth(string s) => WindowFont.GetStringSize(s, HorizontalAlignment.Left, -1, (int)FontSize).X;

    /// <summary>From the outside of a box to its text: the frame, then some room.</summary>
    protected Vector2 Pad => Style.Thickness * Px + new Vector2(FontSize * 0.75f, FontSize * 0.5f);

    // In a list of choices the cursor sits close to the frame and the labels just after it.
    // From the box's left edge:
    float CursorX => Style.Thickness.X * Px + FontSize * 0.5f;
    float ChoiceTextX => CursorX + FontSize * 0.75f;

    /// <summary>The size of a box listing <paramref name="items"/>, one per line.</summary>
    protected Vector2 ChoiceBoxSize(IReadOnlyList<string> items)
    {
        float w = 0;
        foreach (var o in items) w = Math.Max(w, TextWidth(o));
        return new Vector2(ChoiceTextX + w + Pad.X + FontSize * 0.6f, 2 * Pad.Y + items.Count * LineHeight);
    }

    protected void DrawChoices(Rect2 box, IReadOnlyList<string> items, int cursor)
    {
        Style.Draw(this, box, Px);
        var at = box.Position + new Vector2(0, Pad.Y);
        for (int i = 0; i < items.Count; i++)
            DrawText(items[i], at + new Vector2(ChoiceTextX, i * LineHeight));
        if (cursor >= 0 && cursor < items.Count)
            DrawTriangle(at + new Vector2(CursorX, (cursor + 0.5f) * LineHeight), FontSize * 0.3f, down: false, Style.Ink);
    }

    /// <summary>Which of <paramref name="count"/> choices in <paramref name="box"/> is at <paramref name="p"/>.</summary>
    protected int ChoiceAt(Rect2 box, Vector2 p, int count) =>
        Math.Clamp((int)((p.Y - box.Position.Y - Pad.Y) / LineHeight), 0, Math.Max(0, count - 1));

    /// <summary>A line of text whose top-left is <paramref name="topLeft"/>, with the GBA's
    /// light drop shadow below and to the right.</summary>
    protected void DrawText(string line, Vector2 topLeft)
    {
        int size = (int)FontSize;
        var font = WindowFont;
        var pos = topLeft + new Vector2(0, (LineHeight - font.GetHeight(size)) / 2 + font.GetAscent(size));
        float o = Mathf.Max(1f, FontSize * 0.07f);
        DrawString(font, pos + new Vector2(o, o), line, HorizontalAlignment.Left, -1, size, Style.Shadow);
        DrawString(font, pos, line, HorizontalAlignment.Left, -1, size, Style.Ink);
    }

    protected void DrawTriangle(Vector2 c, float s, bool down, Color color)
    {
        var pts = down
            ? new[] { c + new Vector2(-s, -s * 0.6f), c + new Vector2(s, -s * 0.6f), c + new Vector2(0, s * 0.7f) }
            : new[] { c + new Vector2(-s * 0.6f, -s), c + new Vector2(s * 0.7f, 0), c + new Vector2(-s * 0.6f, s) };
        DrawColoredPolygon(pts, color);
    }
}
