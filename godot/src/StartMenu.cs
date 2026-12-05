// The game's start menu, drawn by the client in the top-right corner of the stage over the
// frozen world (Mode.Menu), as the GBA shows it: the items the game built (Snapshot.Menu,
// kind "start") with its cursor, in the menu frame (the player's FRAME option in Emerald). The keyboard moves
// the game's own cursor (raw input); clicking an item chooses it (Intent.Choose).
using Emerald.Bridge;
using Godot;

namespace Gba3d;

public partial class StartMenu : GameWindow
{
    MenuInfo? _menu;
    Rect2 _box;

    public override void _Process(double delta)
    {
        var s = Session.Snapshot;
        // also while the field fades back in with the menu on it (TRANSITION): the fade
        // overlay is drawn over this, so the menu fades in with the world as on the GBA
        _menu = s.Mode is Mode.Menu or Mode.Transition && s.Menu is { Kind: "start", Items.Count: > 0 } m ? m : null;
        Visible = _menu != null;
        if (_menu == null) return;
        UpdateStyle();
        QueueRedraw();
    }

    public override bool _HasPoint(Vector2 point) => Visible && Session.Snapshot.Mode == Mode.Menu && _box.HasPoint(point);

    public override void _GuiInput(InputEvent ev)
    {
        if (_menu == null || ev is not InputEventMouseButton { Pressed: true, ButtonIndex: MouseButton.Left } mb) return;
        Session.Submit(Intent.Choose(_menu.Min + ChoiceAt(_box, mb.Position, _menu.Items.Count)));
        AcceptEvent();
    }

    public override void _Draw()
    {
        if (_menu == null) return;
        Measure();
        var size = ChoiceBoxSize(_menu.Items);
        size.X = Mathf.Max(size.X, FontSize * 6.5f);   // a steady width, whatever the player's name
        _box = new Rect2(Size.X - Margin - size.X, Margin * 0.8f, size.X, size.Y);
        DrawChoices(_box, _menu.Items, _menu.Cursor - _menu.Min);
    }
}
