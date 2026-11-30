// The simple 2D view: a top-down mirror of the overworld drawn from the snapshot and the
// collision grid (no game graphics). It's a Control, so the same node works full-size or
// as a minimap on top of the 3D view.
//
// Left click: walk there (snapped to the nearest reachable tile; Shift = exact tile).
// Right click: talk to the NPC there, or interact with that tile.
using System;
using Emerald.Bridge;
using Godot;

namespace Gba3d;

public partial class MapView2D : Control
{
    public GameSession Session { get; set; } = null!;
    /// <summary>Tiles shown across the shorter side of the control.</summary>
    public int TilesAcross { get; set; } = 25;
    public bool Interactive { get; set; } = true;

    static readonly Color Bg = new(0.05f, 0.05f, 0.07f);
    static readonly Color Wall = new(0.28f, 0.28f, 0.31f);
    static readonly Color Water = new(0.16f, 0.32f, 0.67f);
    static readonly Color Grass = new(0.16f, 0.47f, 0.2f);
    static readonly Color Door = new(0.6f, 0.36f, 0.16f);
    static readonly Color Ledge = new(0.9f, 0.63f, 0.24f);
    static readonly Color PathDot = new(0.94f, 0.86f, 0.31f);
    static readonly Color GoalX = new(1f, 0.31f, 0.31f);

    float _tile = 20;
    Vector2 _centre;   // tile coords at the control's centre

    public override void _Ready()
    {
        ClipContents = true;
        MouseFilter = MouseFilterEnum.Stop;
    }

    public override void _Process(double delta) => QueueRedraw();

    Vector2 ToScreen(Vector2 tile) => Size / 2 + (tile - _centre) * _tile;
    Vector2 ToTile(Vector2 screen) => _centre + (screen - Size / 2) / _tile;

    public static Color TileColor(MapGrid grid, int x, int y, EmeraldData d)
    {
        int beh = grid.BehaviorAtMap(x, y);
        string name = d.MbNames.TryGetValue(beh, out var n) ? n : "";
        if (name.Contains("DOOR") || name.Contains("WARP") || name.EndsWith("_STAIRS")) return Door;
        if (grid.CollisionAt(x, y) != 0) return name.StartsWith("MB_JUMP_") ? Ledge : Wall;
        if (d.Surfable.Contains(beh)) return Water;
        if (d.Encounter.Contains(beh)) return Grass;
        float e = grid.ElevationAt(x, y) * 0.025f;
        return new Color(0.13f + e, 0.14f + e, 0.17f + e);
    }

    public override void _Draw()
    {
        DrawRect(new Rect2(Vector2.Zero, Size), Bg);
        var grid = Session.Host.Grid;
        var pres = Session.Presentation;
        if (grid == null || pres.Player == null)
        {
            DrawString(ThemeDB.FallbackFont, new Vector2(10, 24), "no overworld yet", modulate: Colors.Gray);
            return;
        }
        double frame = pres.RenderFrame;
        _tile = Mathf.Max(4, Mathf.Min(Size.X, Size.Y) / TilesAcross);
        _centre = pres.Player.At(frame) + new Vector2(0.5f, 0.5f);
        var d = Session.Host.Data;
        var (mw, mh) = grid.MapBounds;

        int x0 = Mathf.FloorToInt(ToTile(Vector2.Zero).X) - 1, y0 = Mathf.FloorToInt(ToTile(Vector2.Zero).Y) - 1;
        int x1 = Mathf.CeilToInt(ToTile(Size).X) + 1, y1 = Mathf.CeilToInt(ToTile(Size).Y) + 1;
        for (int y = y0; y <= y1; y++)
        for (int x = x0; x <= x1; x++)
        {
            if (!grid.InBuffer(x, y)) continue;
            var c = TileColor(grid, x, y, d);
            if (x < 0 || y < 0 || x >= mw || y >= mh) c = c.Darkened(0.5f);   // connected maps
            DrawRect(new Rect2(ToScreen(new Vector2(x, y)), new Vector2(_tile - 1, _tile - 1)), c);
        }

        // current path and goal
        if (Session.Host.Controller.Current is { } it)
        {
            if (it.Path != null)
                foreach (var s in it.Path)
                    DrawCircle(ToScreen(new Vector2(s.X + 0.5f, s.Y + 0.5f)), Mathf.Max(2, _tile * 0.12f), PathDot);
            if (it.Goal is { } g)
            {
                var a = ToScreen(new Vector2(g.x, g.y)) + new Vector2(3, 3);
                var b = a + new Vector2(_tile - 7, _tile - 7);
                DrawLine(a, b, GoalX, 2);
                DrawLine(new Vector2(b.X, a.Y), new Vector2(a.X, b.Y), GoalX, 2);
            }
        }

        // objects at their interpolated positions
        foreach (var t in pres.Tracks)
        {
            var c = ToScreen(t.At(frame) + new Vector2(0.5f, 0.5f)) - new Vector2(0, t.Hop(frame) * _tile * 0.5f);
            var color = t.IsPlayer ? Colors.White : t.TrainerType != 0 ? new Color(0.9f, 0.47f, 0.35f) : new Color(0.86f, 0.67f, 1f);
            float r = _tile * 0.4f;
            DrawCircle(c, r, color);
            var (dx, dy) = G.Vec(t.Facing);
            DrawLine(c, c + new Vector2(dx, dy) * r, Colors.Black, Mathf.Max(2, _tile * 0.12f));
            if (!t.IsPlayer && _tile >= 12)
                DrawString(ThemeDB.FallbackFont, c + new Vector2(-4, -r - 2), t.LocalId.ToString(), fontSize: 12);
        }
        DrawRect(new Rect2(Vector2.Zero, Size), new Color(1, 1, 1, 0.15f), filled: false);
    }

    public override void _GuiInput(InputEvent ev)
    {
        if (!Interactive || ev is not InputEventMouseButton { Pressed: true } mb) return;
        if (Session.Snapshot.Mode == Mode.Screen) return;
        var t = ToTile(mb.Position);
        int x = Mathf.FloorToInt(t.X), y = Mathf.FloorToInt(t.Y);
        if (mb.ButtonIndex == MouseButton.Left)
            Session.Submit(Intent.GoTo(x, y, exact: mb.ShiftPressed));
        else if (mb.ButtonIndex == MouseButton.Right)
            Session.Submit(ObjectAt(Session.Snapshot, x, y) is { } o ? Intent.Interact(o.LocalId) : Intent.InteractAt(x, y));
        AcceptEvent();
    }

    public static ObjectInfo? ObjectAt(Snapshot s, int x, int y)
    {
        foreach (var o in s.Objects)
            if (!o.IsPlayer && o.X == x && o.Y == y) return o;
        return null;
    }
}
