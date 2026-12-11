// Builds the client and switches between views.
//
//   2d (default): the simple top-down view fills the stage.
//   3d:           the 3D layer fills the stage and the 2D view becomes a minimap on top.
//   In SCREEN mode (battles, menus, title) the GBA screen covers the stage in either view.
//   The game's screen fades (warps, scripts) are mirrored over the stage.
//
// Command line (after `--`):
//   --rom PATH [--save PATH] [--state PATH]   run a ROM (without --rom: the built-in demo)
//   --3d [--zoom F]                           start in the 3D view (zoom: camera distance, mouse wheel)
//   --no-minimap                              hide the 2D minimap in the 3D view (F2 toggles)
//   --portrait                                stack the view above the GBA screen, for vertical video (F4 toggles)
//   --player-model NAME                       force a player model from assets/quaternius_characters
//   --gender 0|1                              demo only: play as the boy (0) or the girl (1)
//   --window-frame N                          draw windows with frame N (1-20 in Emerald) instead of the game's option
//   --intents "hold:right,40;interact:1;text;choose:0;wait:60"   scripted input (tests, screenshots)
//   --frames N  --screenshot PATH             quit after N frames, saving a screenshot
//   --seed N                                  seed the random numbers (NPCs' idle animations), for repeatable screenshots
using System;
using System.Collections.Generic;
using System.Globalization;
using Emerald.Bridge;
using Godot;

namespace Gba3d;

public partial class Main : Node
{
    GameSession _session = null!;
    Control _stage = null!;
    MapView2D _map = null!;
    TextureRect _bigScreen = null!;
    ColorRect _backdrop = null!;
    ColorRect _fade = null!;
    GbaScreen _gba = null!;
    SubViewportContainer? _view3d;
    bool _use3d, _portrait, _hideMinimap;
    BoxContainer _root = null!;
    VBoxContainer _side = null!;
    Hud _hud = null!;
    float _zoom = 1f;
    string? _playerModel;

    readonly Queue<string> _script = new();
    Intent? _scriptIntent;
    int _scriptWait, _scriptHold;
    int _framesLeft = -1;
    string? _screenshot;

    public string ViewName => _use3d ? "3d" : "2d";
    public string PlayerAnimation => _use3d ? _view3d?.GetNode<World3D>("Viewport/World3D").PlayerAnimation ?? "" : "";

    public override void _Ready()
    {
        var args = ParseArgs(OS.GetCmdlineUserArgs());
        _session = new GameSession { Name = "Session" };
        AddChild(_session);
        try
        {
            _session.Open(args.GetValueOrDefault("rom"), args.GetValueOrDefault("save"), args.GetValueOrDefault("state"),
                          args.TryGetValue("gender", out var gs) ? int.Parse(gs, CultureInfo.InvariantCulture) : 0);
        }
        catch (Exception e) when (e is CoreException or InvalidOperationException or System.IO.IOException)
        {
            GD.PrintErr(e.Message);
            var label = new Label { Text = $"Could not start:\n{e.Message}", AutowrapMode = TextServer.AutowrapMode.WordSmart };
            label.SetAnchorsPreset(Control.LayoutPreset.FullRect);
            AddChild(label);
            SetProcess(false);
            SetPhysicsProcess(false);
            _session.SetPhysicsProcess(false);
            if (args.ContainsKey("frames")) GetTree().CallDeferred(SceneTree.MethodName.Quit, 1);
            return;
        }
        if (args.TryGetValue("window-frame", out var wf))
            _session.WindowFrameOverride = int.Parse(wf, CultureInfo.InvariantCulture) - 1;
        if (args.TryGetValue("intents", out var intents))
            foreach (var s in intents.Split(';', StringSplitOptions.RemoveEmptyEntries)) _script.Enqueue(s.Trim());
        if (args.TryGetValue("frames", out var f)) _framesLeft = int.Parse(f, CultureInfo.InvariantCulture);
        if (args.TryGetValue("seed", out var seed)) GD.Seed(ulong.Parse(seed, CultureInfo.InvariantCulture));
        _screenshot = args.GetValueOrDefault("screenshot");
        if (args.TryGetValue("zoom", out var z)) _zoom = float.Parse(z, CultureInfo.InvariantCulture);
        _playerModel = args.GetValueOrDefault("player-model");

        var root = new BoxContainer { Name = "UI" };
        _root = root;
        root.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        AddChild(root);

        _stage = new Control { Name = "Stage", SizeFlagsHorizontal = Control.SizeFlags.ExpandFill, ClipContents = true };
        root.AddChild(_stage);
        _map = new MapView2D { Name = "Map2D", Session = _session };
        _stage.AddChild(_map);
        // the game's dialogue, in the client's own message box
        _stage.AddChild(new DialogueBox { Name = "Dialogue", Session = _session });
        _stage.AddChild(new StartMenu { Name = "StartMenu", Session = _session });
        _stage.AddChild(new SaveInfoWindow { Name = "SaveInfo", Session = _session });
        // a battle transition's main effect, reworking all of the above as the game's screen does
        var transition = new BattleTransitionOverlay { Name = "BattleTransition", Session = _session };
        _stage.AddChild(transition);
        // the game's screen fades (warps, scripts), over the 2D and 3D views and the minimap
        _fade = new ColorRect { Name = "Fade", Visible = false, MouseFilter = Control.MouseFilterEnum.Ignore };
        _fade.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _stage.AddChild(_fade);
        _backdrop = new ColorRect { Name = "Backdrop", Color = new Color(0.05f, 0.05f, 0.07f), Visible = false, MouseFilter = Control.MouseFilterEnum.Ignore };
        _backdrop.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _stage.AddChild(_backdrop);
        _bigScreen = new TextureRect
        {
            Name = "BigScreen", TextureFilter = CanvasItem.TextureFilterEnum.Nearest, ExpandMode = TextureRect.ExpandModeEnum.IgnoreSize,
            StretchMode = TextureRect.StretchModeEnum.KeepAspectCentered, Visible = false, MouseFilter = Control.MouseFilterEnum.Ignore,
        };
        _bigScreen.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _stage.AddChild(_bigScreen);

        var side = new VBoxContainer { Name = "Side" };
        _side = side;
        root.AddChild(side);
        _gba = new GbaScreen { Name = "GbaScreen", Session = _session, CustomMinimumSize = new Vector2(480, 320) };
        transition.GameScreen = () => _gba.Screen;
        side.AddChild(_gba);
        _hud = new Hud { Name = "Hud", Session = _session, Main = this, SizeFlagsVertical = Control.SizeFlags.ExpandFill };
        side.AddChild(_hud);

        _hideMinimap = args.ContainsKey("no-minimap");
        SetPortrait(args.ContainsKey("portrait"));
        SetView(args.ContainsKey("3d"));
    }

    static Dictionary<string, string> ParseArgs(string[] argv)
    {
        var d = new Dictionary<string, string>();
        for (int i = 0; i < argv.Length; i++)
        {
            if (!argv[i].StartsWith("--")) continue;
            var key = argv[i][2..];
            if (key.Contains('=')) { var kv = key.Split('=', 2); d[kv[0]] = kv[1]; }
            else if (i + 1 < argv.Length && !argv[i + 1].StartsWith("--")) d[key] = argv[++i];
            else d[key] = "";
        }
        return d;
    }

    /// <summary>Landscape: the stage beside the GBA screen and the HUD. Portrait: the stage on top
    /// and the GBA screen full-width underneath it (no HUD), for filming vertical video.</summary>
    public void SetPortrait(bool portrait)
    {
        _portrait = portrait;
        _root.Vertical = portrait;
        _hud.Visible = !portrait;
        _side.SizeFlagsHorizontal = portrait ? Control.SizeFlags.ExpandFill : Control.SizeFlags.Fill;
        _stage.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        _stage.SizeFlagsVertical = portrait ? Control.SizeFlags.ShrinkBegin : Control.SizeFlags.Fill;
        _stage.CustomMinimumSize = Vector2.Zero;
        _side.CustomMinimumSize = portrait ? Vector2.Zero : new Vector2(492, 0);
        _gba.CustomMinimumSize = portrait ? Vector2.Zero : new Vector2(480, 320);
        _gba.SizeFlagsHorizontal = Control.SizeFlags.ExpandFill;
        if (portrait && DisplayServer.GetName() != "headless")
        {
            var win = GetWindow();
            if (win.Size.X > win.Size.Y) win.Size = new Vector2I(540, 720);
        }
    }

    /// <summary>Switch between the 2D view and the 3D layer (created on first use).</summary>
    public void SetView(bool use3d)
    {
        _use3d = use3d;
        if (use3d && _view3d == null)
        {
            _view3d = new SubViewportContainer { Name = "View3D", Stretch = true };
            _view3d.SetAnchorsPreset(Control.LayoutPreset.FullRect);
            var vp = new SubViewport { Name = "Viewport", HandleInputLocally = true, Msaa3D = Viewport.Msaa.Msaa2X };
            vp.AddChild(new World3D { Name = "World3D", Session = _session, Zoom = _zoom, PlayerModelOverride = _playerModel });
            _view3d.AddChild(vp);
            _stage.AddChild(_view3d);
            _stage.MoveChild(_view3d, 0);   // behind the 2D minimap and the big GBA screen
        }
        if (_view3d != null) _view3d.Visible = use3d;
        if (use3d)
        {
            // 2D view becomes a minimap in the top-left corner
            _map.SetAnchorsPreset(Control.LayoutPreset.TopLeft);
            _map.Position = new Vector2(8, 8);
            _map.Size = new Vector2(220, 180);
            _map.TilesAcross = 15;
        }
        else
        {
            _map.SetAnchorsPreset(Control.LayoutPreset.FullRect);
            _map.OffsetLeft = _map.OffsetTop = _map.OffsetRight = _map.OffsetBottom = 0;
            _map.TilesAcross = 25;
        }
    }

    public override void _UnhandledInput(InputEvent ev)
    {
        if (ev is InputEventKey { Pressed: true, Echo: false, PhysicalKeycode: Key.F3 })
        {
            SetView(!_use3d);
            GetViewport().SetInputAsHandled();
        }
        else if (ev is InputEventKey { Pressed: true, Echo: false, PhysicalKeycode: Key.F2 })
        {
            _hideMinimap = !_hideMinimap;
            GetViewport().SetInputAsHandled();
        }
        else if (ev is InputEventKey { Pressed: true, Echo: false, PhysicalKeycode: Key.F4 })
        {
            SetPortrait(!_portrait);
            GetViewport().SetInputAsHandled();
        }
    }

    public override void _Process(double delta)
    {
        // portrait: the GBA screen keeps its 3:2 shape across the full width
        if (_portrait)
        {
            // the view and the GBA screen are the same height (3:2, like the GBA screen)
            var h = _root.Size.X / 1.5f;
            _gba.CustomMinimumSize = new Vector2(0, h);
            _stage.CustomMinimumSize = new Vector2(0, h);
        }
        bool screen = _session.Snapshot.Mode == Mode.Screen;
        _bigScreen.Visible = _backdrop.Visible = screen;
        if (screen && _bigScreen.Texture == null) _bigScreen.Texture = _gba.Screen;
        _map.Visible = !screen && !(_use3d && _hideMinimap);   // in 2D the map is the view itself
        var fade = _session.Snapshot.Fade;
        _fade.Visible = fade.Amount > 0 && !screen;
        _fade.Color = new Color(fade.R / 255f, fade.G / 255f, fade.B / 255f, fade.Amount);
    }

    public override void _PhysicsProcess(double delta)
    {
        RunScript();
        if (_framesLeft > 0 && --_framesLeft == 0)
        {
            // stop the game where it is: the screenshot waits for the next drawn frame, and a slow
            // renderer runs several physics ticks per frame
            _session.SetPhysicsProcess(false);
            CallDeferred(MethodName.Finish);
        }
    }

    void RunScript()
    {
        if (_scriptHold > 0 && --_scriptHold == 0) _session.ScriptKeys = 0;
        if (_scriptWait > 0) { _scriptWait--; return; }
        if (_scriptIntent is { Finished: false }) return;
        if (_scriptIntent != null) { GD.Print($"[script] {_scriptIntent}"); _scriptIntent = null; }
        if (_script.Count == 0) return;
        var cmd = _script.Dequeue();
        var parts = cmd.Split(':', 2);
        if (parts[0] == "hold")
        {
            // hold:BUTTONS,FRAMES  e.g. hold:right,40  hold:up+b,24  (raw input, like the keyboard)
            var hp = parts[1].Split(',');
            uint keys = 0;
            foreach (var b in hp[0].Split('+'))
                keys |= b.ToLowerInvariant() switch
                {
                    "up" => Keys.Up, "down" => Keys.Down, "left" => Keys.Left, "right" => Keys.Right,
                    "a" => Keys.A, "b" => Keys.B, "start" => Keys.Start, "select" => Keys.Select,
                    _ => throw new ArgumentException($"unknown button {b}"),
                };
            _session.ScriptKeys = keys;
            _scriptHold = _scriptWait = int.Parse(hp[1], CultureInfo.InvariantCulture);
            return;
        }
        int[] nums = parts.Length > 1 ? Array.ConvertAll(parts[1].Split(','), s => int.Parse(s, CultureInfo.InvariantCulture)) : Array.Empty<int>();
        Intent? it = parts[0] switch
        {
            "interact" => nums.Length == 1 ? Intent.Interact(nums[0]) : Intent.InteractAt(nums[0], nums[1]),
            "text" => Intent.AdvanceText(untilClosed: true),
            "choose" => Intent.Choose(nums[0]),
            "view3d" => null,
            "view2d" => null,
            "wait" => null,
            _ => throw new ArgumentException($"unknown script command {cmd}"),
        };
        if (parts[0] == "wait") _scriptWait = nums[0];
        if (parts[0] == "view3d") SetView(true);
        if (parts[0] == "view2d") SetView(false);
        if (it != null) _scriptIntent = _session.Submit(it);
    }

    async void Finish()
    {
        if (_screenshot != null)
        {
            await ToSignal(RenderingServer.Singleton, RenderingServer.SignalName.FramePostDraw);
            GetViewport().GetTexture().GetImage().SavePng(_screenshot);
            GD.Print($"saved {_screenshot}");
        }
        GetTree().Quit();
    }
}
