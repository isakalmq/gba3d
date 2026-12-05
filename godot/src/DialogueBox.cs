// The game's dialogue, drawn by the client over the stage: the text the game is printing
// (Snapshot.Text, page by page and character by character, as the GBA shows it) in a
// modern font, in a frame styled after the game's own (GameWindow). A yes/no box above it
// is a menu, in the menu frame (the player's FRAME option in Emerald). Clicking the box advances the text and
// clicking an answer chooses it; both go to the game as intents.
using System;
using Emerald.Bridge;
using Godot;

namespace Gba3d;

public partial class DialogueBox : GameWindow
{
    string _page = "";
    bool _arrow;
    MenuInfo? _menu;
    Rect2 _box, _menuBox;

    protected override WindowKind Kind => WindowKind.Dialogue;

    public override void _Process(double delta)
    {
        var s = Session.Snapshot;
        var text = s.Mode != Mode.Screen ? s.Text : null;
        Visible = text != null;
        if (text == null) return;
        _page = text.Box();
        _menu = s.Menu is { Kind: "yesno", Items.Count: > 0 } m ? m : null;
        UpdateStyle();
        // the game's down arrow, only at a page prompt (there's more text); the last page
        // waits for A without one, as on the GBA
        _arrow = text.Waiting;
        QueueRedraw();
    }

    public override bool _HasPoint(Vector2 point) =>
        Visible && (_box.HasPoint(point) || (_menu != null && _menuBox.HasPoint(point)));

    public override void _GuiInput(InputEvent ev)
    {
        if (ev is not InputEventMouseButton { Pressed: true, ButtonIndex: MouseButton.Left } mb) return;
        if (_menu is { } m && _menuBox.HasPoint(mb.Position))
        {
            int choice = 0;
            InStyle(MenuStyle, () => choice = ChoiceAt(_menuBox, mb.Position, m.Items.Count));
            Session.Submit(Intent.Choose(choice));
        }
        else Session.Submit(Intent.AdvanceText());
        AcceptEvent();
    }

    void Layout()
    {
        Measure();
        float maxW = Size.X - 2 * Margin;
        float textW = 0;
        foreach (var line in _page.Split('\n')) textW = Math.Max(textW, TextWidth(line));
        // the game wraps its lines for its own 6-pixel font; scale down if one doesn't fit
        if (textW + 2 * Pad.X > maxW) Measure(FontSize * (maxW - 2 * Pad.X) / textW);
        float w = Mathf.Min(maxW, FontSize * 26f);
        float h = 2 * Pad.Y + 2 * LineHeight;
        _box = new Rect2((Size.X - w) / 2, Size.Y - h - Margin * 0.8f, w, h);
        if (_menu is { } m)
        {
            var size = Vector2.Zero;
            InStyle(MenuStyle, () => size = ChoiceBoxSize(m.Items));
            _menuBox = new Rect2(_box.End.X - size.X, _box.Position.Y - size.Y - Px * 4, size.X, size.Y);
        }
    }

    /// <summary>The game's "more text" arrow (graphics/fonts/down_arrow.png): a block that
    /// narrows to a point, filled and outlined in the style's arrow colours. <paramref name="w"/>
    /// is its width, <paramref name="c"/> its centre.</summary>
    void DrawMoreArrow(Vector2 c, float w)
    {
        Vector2[] Shape(float inset)
        {
            // the point's edges run at 45°, so the inner shape's shoulder rises to keep the outline even
            float h = w / 2 - inset, top = -w / 2 + inset, shoulder = -inset * 0.414f, tip = w / 2 - inset * 1.414f;
            return new[]
            {
                c + new Vector2(-h, top), c + new Vector2(h, top), c + new Vector2(h, shoulder),
                c + new Vector2(0, tip), c + new Vector2(-h, shoulder),
            };
        }
        DrawColoredPolygon(Shape(0), Style.ArrowOutline);
        DrawColoredPolygon(Shape(w * 0.14f), Style.Arrow);
    }

    public override void _Draw()
    {
        Layout();
        Style.Draw(this, _box, Px);
        var lines = _page.Split('\n');
        for (int i = 0; i < lines.Length; i++)
            DrawText(lines[i], _box.Position + Pad + new Vector2(0, i * LineHeight));
        if (_arrow)
        {
            float bob = (MathF.Abs(MathF.Sin(Time.GetTicksMsec() / 1000f * 4.5f)) - 0.5f) * Px * 2f;
            // where the game draws it: at its text printer's position, just after the last
            // character printed on the page
            float w = FontSize * 0.8f;
            int last = lines.Length - 1;
            var c = _box.Position + Pad + new Vector2(TextWidth(lines[last]) + FontSize * 0.2f + w / 2, (last + 0.5f) * LineHeight + bob);
            DrawMoreArrow(c, w);
        }
        if (_menu is { } m) InStyle(MenuStyle, () => DrawChoices(_menuBox, m.Items, m.Cursor));
    }
}
