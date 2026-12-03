// The game's dialogue, drawn by the client over the stage: the text the game is printing
// (Snapshot.Text, page by page and character by character, as the GBA shows it) in a
// modern font (Nunito, assets/fonts), in a frame styled after the game's own (WindowStyle,
// the dialogue box's style). A yes/no box gets the same frame, so the two read as one
// dialogue. Clicking the box advances the text and clicking an answer chooses it; both go
// to the game as intents.
using System;
using Emerald.Bridge;
using Godot;

namespace Gba3d;

public partial class DialogueBox : Control
{
    public GameSession Session { get; set; } = null!;

    static readonly string[] YesNo = { "YES", "NO" };

    Font _font = null!;
    string _page = "";
    bool _arrow;
    MenuInfo? _menu;
    WindowStyle _style = WindowStyle.Plain;   // the dialogue box's, and the yes/no box's with it
    Rect2 _box, _menuBox;
    float _fontSize, _lineHeight, _px;

    public override void _Ready()
    {
        SetAnchorsPreset(LayoutPreset.FullRect);
        MouseFilter = MouseFilterEnum.Stop;   // only inside the boxes, see _HasPoint
        MouseDefaultCursorShape = CursorShape.PointingHand;
        var file = GD.Load<FontFile>("res://assets/fonts/Nunito.ttf");
        _font = new FontVariation
        {
            BaseFont = file,
            VariationOpentype = new Godot.Collections.Dictionary { { TextServerManager.GetPrimaryInterface().NameToTag("wght"), 650 } },
        };
        Visible = false;
    }

    public override void _Process(double delta)
    {
        var s = Session.Snapshot;
        var text = s.Mode != Mode.Screen ? s.Text : null;
        Visible = text != null;
        if (text == null) return;
        _page = text.Box();
        _menu = s.Menu is { Kind: "yesno" } m ? m : null;
        int frame = Session.WindowFrame;
        _style = Session.Windows.For(WindowKind.Dialogue, frame);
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
        if (_menu != null && _menuBox.HasPoint(mb.Position))
        {
            int row = (int)((mb.Position.Y - _menuBox.Position.Y - Pad(_style).Y) / _lineHeight);
            Session.Submit(Intent.Choose(Math.Clamp(row, 0, YesNo.Length - 1)));
        }
        else Session.Submit(Intent.AdvanceText());
        AcceptEvent();
    }

    /// <summary>From the outside of a box to its text: the frame, then some room.</summary>
    Vector2 Pad(WindowStyle s) => s.Thickness * _px + new Vector2(_fontSize * 0.75f, _fontSize * 0.5f);

    // The yes/no box's cursor sits close to the frame (closer than the text sits in the
    // dialogue box), and its answers just after the cursor. From the box's left edge:
    float MenuCursorX => _style.Thickness.X * _px + _fontSize * 0.5f;
    float MenuTextX => MenuCursorX + _fontSize * 0.75f;

    void Layout()
    {
        _fontSize = Mathf.Clamp(Size.Y * 0.042f, 17f, 30f);
        float margin = Mathf.Max(12f, Size.X * 0.03f);
        float maxW = Size.X - 2 * margin;
        float textW = 0;
        foreach (var line in _page.Split('\n'))
            textW = Math.Max(textW, _font.GetStringSize(line, HorizontalAlignment.Left, -1, (int)_fontSize).X);
        _lineHeight = _font.GetHeight((int)_fontSize) * 1.08f;
        _px = _lineHeight / Session.Windows.LinePx;
        // the game wraps its lines for its own 6-pixel font; scale down if one doesn't fit
        float padX = Pad(_style).X;
        if (textW + 2 * padX > maxW)
        {
            _fontSize *= (maxW - 2 * padX) / textW;
            _lineHeight = _font.GetHeight((int)_fontSize) * 1.08f;
        }
        var pad = Pad(_style);
        float w = Mathf.Min(maxW, _fontSize * 26f);
        float h = 2 * pad.Y + 2 * _lineHeight;
        _box = new Rect2((Size.X - w) / 2, Size.Y - h - margin * 0.8f, w, h);

        var mpad = Pad(_style);
        float mw = 0;
        foreach (var o in YesNo) mw = Math.Max(mw, _font.GetStringSize(o, HorizontalAlignment.Left, -1, (int)_fontSize).X);
        mw += MenuTextX + mpad.X + _fontSize * 0.6f;   // some room after the longest answer
        float mh = 2 * mpad.Y + YesNo.Length * _lineHeight;
        _menuBox = new Rect2(_box.End.X - mw, _box.Position.Y - mh - _px * 4, mw, mh);
    }

    public override void _Draw()
    {
        Layout();
        _style.Draw(this, _box, _px);
        var pad = Pad(_style);
        var lines = _page.Split('\n');
        for (int i = 0; i < lines.Length; i++)
            DrawText(lines[i], _box.Position + pad + new Vector2(0, i * _lineHeight), _style);
        if (_arrow)
        {
            float bob = MathF.Abs(MathF.Sin(Time.GetTicksMsec() / 1000f * 4.5f)) * _px * 2f;
            var c = new Vector2(_box.End.X - pad.X * 0.85f, _box.End.Y - pad.Y - _lineHeight * 0.35f + bob);
            DrawTriangle(c, _fontSize * 0.22f, down: true, _style.Arrow);
        }
        if (_menu is { } m)
        {
            _style.Draw(this, _menuBox, _px);
            var at = _menuBox.Position + new Vector2(0, Pad(_style).Y);
            for (int i = 0; i < YesNo.Length; i++)
                DrawText(YesNo[i], at + new Vector2(MenuTextX, i * _lineHeight), _style);
            int cur = Math.Clamp(m.Cursor, 0, YesNo.Length - 1);
            DrawTriangle(at + new Vector2(MenuCursorX, (cur + 0.5f) * _lineHeight), _fontSize * 0.22f, down: false, _style.Ink);
        }
    }

    /// <summary>A line of text whose top-left is <paramref name="topLeft"/>, with the GBA's
    /// light drop shadow below and to the right.</summary>
    void DrawText(string line, Vector2 topLeft, WindowStyle style)
    {
        int size = (int)_fontSize;
        var pos = topLeft + new Vector2(0, (_lineHeight - _font.GetHeight(size)) / 2 + _font.GetAscent(size));
        float o = Mathf.Max(1f, _fontSize * 0.07f);
        DrawString(_font, pos + new Vector2(o, o), line, HorizontalAlignment.Left, -1, size, style.Shadow);
        DrawString(_font, pos, line, HorizontalAlignment.Left, -1, size, style.Ink);
    }

    void DrawTriangle(Vector2 c, float s, bool down, Color color)
    {
        var pts = down
            ? new[] { c + new Vector2(-s, -s * 0.6f), c + new Vector2(s, -s * 0.6f), c + new Vector2(0, s * 0.7f) }
            : new[] { c + new Vector2(-s * 0.6f, -s), c + new Vector2(s * 0.7f, 0), c + new Vector2(-s * 0.6f, s) };
        DrawColoredPolygon(pts, color);
    }
}
