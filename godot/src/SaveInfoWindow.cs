// The save dialog's info window, drawn by the client in the top-left corner of the stage
// while the game asks whether to save (Snapshot.SaveInfo): where the player is, then a row
// per entry (the player's name, badges, Pokédex, play time) with its value on the right, as
// the GBA shows it, in the menu frame (the player's FRAME option in Emerald). It's only
// shown, never clicked.
using System;
using Emerald.Bridge;
using Godot;

namespace Gba3d;

public partial class SaveInfoWindow : GameWindow
{
    SaveInfo? _info;

    public override void _Ready()
    {
        base._Ready();
        MouseFilter = MouseFilterEnum.Ignore;
    }

    public override void _Process(double delta)
    {
        var s = Session.Snapshot;
        _info = s.Mode != Mode.Screen ? s.SaveInfo : null;
        Visible = _info != null;
        if (_info == null) return;
        UpdateStyle();
        QueueRedraw();
    }

    public override bool _HasPoint(Vector2 point) => false;

    public override void _Draw()
    {
        if (_info == null) return;
        Measure();
        float gap = FontSize * 1.5f, w = TextWidth(_info.Location);
        foreach (var r in _info.Rows) w = Math.Max(w, TextWidth(r.Label) + gap + TextWidth(r.Value));
        w = Mathf.Max(w, FontSize * 9f);   // a steady width, as the game's fixed-size window
        var box = new Rect2(Margin, Margin * 0.8f, w + 2 * Pad.X, 2 * Pad.Y + (_info.Rows.Count + 1) * LineHeight);
        Style.Draw(this, box, Px);
        var at = box.Position + Pad;
        DrawText(_info.Location, at);
        for (int i = 0; i < _info.Rows.Count; i++)
        {
            var row = _info.Rows[i];
            var y = (i + 1) * LineHeight;
            DrawText(row.Label, at + new Vector2(0, y));
            DrawText(row.Value, at + new Vector2(w - TextWidth(row.Value), y));
        }
    }
}
