// The game's dialogue, drawn by the client over the stage: the text the game is printing
// (Snapshot.Text, page by page and character by character, as the GBA shows it) in a
// modern font (Nunito, assets/fonts), in a frame styled after the game's message window.
// A yes/no menu gets a small box of its own with the cursor. Clicking the box advances the
// text and clicking an answer chooses it; both go to the game as intents.
using System;
using Emerald.Bridge;
using Godot;

namespace Gba3d;

public partial class DialogueBox : Control
{
    public GameSession Session { get; set; } = null!;

    // the frame: a dark outline, a light blue-grey band, a thin inner line, a white page;
    // text in dark grey with a light shadow, as the GBA prints it
    static readonly Color Outline = new("39414f"), Band = new("a9c6d6"), BandLight = new("d8e8ee"),
        Page = new("fbfbf8"), Ink = new("3b3d45"), InkShadow = new("d5d5cd"), ArrowColor = new("e2553f");
    static readonly string[] YesNo = { "YES", "NO" };

    Font _font = null!;
    string _page = "";
    bool _arrow;
    MenuInfo? _menu;
    Rect2 _box, _menuBox;
    float _fontSize, _lineHeight;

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
            int row = (int)((mb.Position.Y - _menuBox.Position.Y - Pad) / _lineHeight);
            Session.Submit(Intent.Choose(Math.Clamp(row, 0, YesNo.Length - 1)));
        }
        else Session.Submit(Intent.AdvanceText());
        AcceptEvent();
    }

    float Unit => _fontSize / 5f;       // frame thickness and corner sizes scale with the text
    float Pad => _fontSize * 0.95f;

    void Layout()
    {
        _fontSize = Mathf.Clamp(Size.Y * 0.042f, 17f, 30f);
        float margin = Mathf.Max(12f, Size.X * 0.03f);
        float maxW = Size.X - 2 * margin;
        float textW = 0;
        foreach (var line in _page.Split('\n'))
            textW = Math.Max(textW, _font.GetStringSize(line, HorizontalAlignment.Left, -1, (int)_fontSize).X);
        // the game wraps its lines for its own 6-pixel font; scale down if one doesn't fit
        if (textW + 2 * Pad > maxW) _fontSize *= (maxW - 2 * Pad) / (textW + 2 * Pad);
        _lineHeight = _font.GetHeight((int)_fontSize) * 1.08f;
        float w = Mathf.Min(maxW, _fontSize * 26f);
        float h = 2 * Pad + 2 * _lineHeight;
        _box = new Rect2((Size.X - w) / 2, Size.Y - h - margin * 0.8f, w, h);

        float mw = 0;
        foreach (var o in YesNo) mw = Math.Max(mw, _font.GetStringSize(o, HorizontalAlignment.Left, -1, (int)_fontSize).X);
        mw += 2 * Pad + _fontSize * 1.2f;
        float mh = 2 * Pad + YesNo.Length * _lineHeight;
        _menuBox = new Rect2(_box.End.X - mw, _box.Position.Y - mh - Unit * 2, mw, mh);
    }

    public override void _Draw()
    {
        Layout();
        DrawFrame(_box);
        var lines = _page.Split('\n');
        for (int i = 0; i < lines.Length; i++)
            DrawText(lines[i], new Vector2(_box.Position.X + Pad, _box.Position.Y + Pad + i * _lineHeight));
        if (_arrow)
        {
            float bob = MathF.Abs(MathF.Sin(Time.GetTicksMsec() / 1000f * 4.5f)) * Unit * 0.9f;
            var c = new Vector2(_box.End.X - Pad * 1.05f, _box.End.Y - Pad * 0.95f + bob);
            DrawTriangle(c, Unit * 1.1f, down: true, ArrowColor);
        }
        if (_menu is { } m)
        {
            DrawFrame(_menuBox);
            float x = _menuBox.Position.X + Pad + _fontSize * 1.2f;
            for (int i = 0; i < YesNo.Length; i++)
                DrawText(YesNo[i], new Vector2(x, _menuBox.Position.Y + Pad + i * _lineHeight));
            int cur = Math.Clamp(m.Cursor, 0, YesNo.Length - 1);
            var c = new Vector2(_menuBox.Position.X + Pad + Unit * 0.9f, _menuBox.Position.Y + Pad + (cur + 0.5f) * _lineHeight);
            DrawTriangle(c, Unit * 1.1f, down: false, Ink);
        }
    }

    /// <summary>A line of text whose top-left is <paramref name="topLeft"/>, with the GBA's
    /// light drop shadow below and to the right.</summary>
    void DrawText(string line, Vector2 topLeft)
    {
        int size = (int)_fontSize;
        var pos = topLeft + new Vector2(0, (_lineHeight - _font.GetHeight(size)) / 2 + _font.GetAscent(size));
        float o = Mathf.Max(1f, _fontSize * 0.07f);
        DrawString(_font, pos + new Vector2(o, o), line, HorizontalAlignment.Left, -1, size, InkShadow);
        DrawString(_font, pos, line, HorizontalAlignment.Left, -1, size, Ink);
    }

    /// <summary>The window frame: a soft shadow, a dark rounded outline, a light band with a
    /// highlight along its top, a thin inner line, and the page.</summary>
    void DrawFrame(Rect2 r)
    {
        float u = Unit;
        DrawBox(r, Outline, u * 3.2f, shadow: true);
        DrawBox(r.Grow(-u * 0.6f), Band, u * 2.6f);
        DrawBox(new Rect2(r.Position + new Vector2(u * 1.2f, u * 0.6f), new Vector2(r.Size.X - u * 2.4f, u * 0.5f)), BandLight, u * 0.25f);
        DrawBox(r.Grow(-u * 1.55f), Outline, u * 1.7f);
        DrawBox(r.Grow(-u * 1.9f), Page, u * 1.4f);
    }

    void DrawBox(Rect2 r, Color color, float radius, bool shadow = false)
    {
        var sb = new StyleBoxFlat { BgColor = color, AntiAliasing = true, AntiAliasingSize = 0.8f };
        sb.SetCornerRadiusAll(Mathf.RoundToInt(radius));
        if (shadow)
        {
            sb.ShadowColor = new Color(0, 0, 0, 0.35f);
            sb.ShadowSize = Mathf.RoundToInt(Unit * 2.5f);
            sb.ShadowOffset = new Vector2(0, Unit * 0.8f);
        }
        DrawStyleBox(sb, r);
    }

    void DrawTriangle(Vector2 c, float s, bool down, Color color)
    {
        var pts = down
            ? new[] { c + new Vector2(-s, -s * 0.6f), c + new Vector2(s, -s * 0.6f), c + new Vector2(0, s * 0.7f) }
            : new[] { c + new Vector2(-s * 0.6f, -s), c + new Vector2(s * 0.7f, 0), c + new Vector2(-s * 0.6f, s) };
        DrawColoredPolygon(pts, color);
    }
}
