// The game's dialogue, drawn by the client over the stage: the text the game is printing
// (Snapshot.Text, page by page and character by character, as the GBA shows it) in a
// modern font, in a frame styled after the game's own (GameWindow). A yes/no box gets the
// same frame, so the two read as one dialogue. Clicking the box advances the text and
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

    public override void _Process(double delta)
    {
        var s = Session.Snapshot;
        var text = s.Mode != Mode.Screen ? s.Text : null;
        Visible = text != null;
        if (text == null) return;
        _page = text.Box();
        _menu = s.Menu is { Kind: "yesno", Items.Count: > 0 } m ? m : null;
        UpdateStyle();
        // the game's down arrow at a page prompt; also once the last page is out, so it's
        // clear the box is waiting to be closed
        _arrow = text.Waiting || (!text.Printing && s.Menu == null);
        QueueRedraw();
    }

    public override bool _HasPoint(Vector2 point) =>
        Visible && (_box.HasPoint(point) || (_menu != null && _menuBox.HasPoint(point)));

    public override void _GuiInput(InputEvent ev)
    {
        if (ev is not InputEventMouseButton { Pressed: true, ButtonIndex: MouseButton.Left } mb) return;
        if (_menu is { } m && _menuBox.HasPoint(mb.Position))
            Session.Submit(Intent.Choose(ChoiceAt(_menuBox, mb.Position, m.Items.Count)));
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
            var size = ChoiceBoxSize(m.Items);
            _menuBox = new Rect2(_box.End.X - size.X, _box.Position.Y - size.Y - Px * 4, size.X, size.Y);
        }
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
            float bob = MathF.Abs(MathF.Sin(Time.GetTicksMsec() / 1000f * 4.5f)) * Px * 2f;
            var c = new Vector2(_box.End.X - Pad.X * 0.85f, _box.End.Y - Pad.Y - LineHeight * 0.35f + bob);
            DrawTriangle(c, FontSize * 0.22f, down: true, Style.Arrow);
        }
        if (_menu is { } m) DrawChoices(_menuBox, m.Items, m.Cursor);
    }
}
