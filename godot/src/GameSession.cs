// Owns the emulator. Steps it exactly once per physics tick (60 Hz), feeds the result to
// the shared Presentation, and tells the views. Views never touch the emulator: they read
// Session.Last / Session.Presentation and send intents through Submit().
using System;
using System.Collections.Generic;
using System.IO;
using Emerald.Bridge;
using Godot;

namespace Gba3d;

public partial class GameSession : Node
{
    public EmeraldHost Host { get; private set; } = null!;
    public Presentation Presentation { get; } = new();
    public FrameResult? Last { get; private set; }
    public Snapshot Snapshot => Host.Snapshot;
    public int Speed { get; set; } = 1;
    public string? StatePath { get; set; }
    public bool IsDemo { get; private set; }

    /// <summary>How the game's windows look (from the game's data), and which frame they use:
    /// the player's FRAME option, unless <see cref="WindowFrameOverride"/> forces one.</summary>
    public WindowStyles Windows { get; private set; } = new();
    public int? WindowFrameOverride { get; set; }
    public int WindowFrame => WindowFrameOverride ?? Snapshot.WindowFrame;

    /// <summary>Recent intents (newest first) and events, for the HUD.</summary>
    public LinkedList<Intent> RecentIntents { get; } = new();
    public LinkedList<string> RecentEvents { get; } = new();

    public event Action<FrameResult>? Stepped;

    public void Open(string? rom, string? save, string? state, int demoGender = 0)
    {
        if (rom == null)
        {
            Host = new EmeraldHost(FakeEmerald.Demo(demoGender));
            IsDemo = true;
        }
        else
        {
            Host = EmeraldHost.Open(rom, save);
            StatePath = state ?? Path.ChangeExtension(rom, ".ss1");
            if (state != null && File.Exists(state)) Host.LoadState(File.ReadAllBytes(state));
        }
        Presentation.Reset(Host.Snapshot);
        Windows = WindowStyles.Load(Host.Data.GameCode);
    }

    public Intent Submit(Intent intent)
    {
        Host.Submit(intent);
        RecentIntents.AddFirst(intent);
        while (RecentIntents.Count > 6) RecentIntents.RemoveLast();
        return intent;
    }

    static readonly (Key key, uint bit)[] KeyMap =
    {
        (Key.Up, Keys.Up), (Key.Down, Keys.Down), (Key.Left, Keys.Left), (Key.Right, Keys.Right),
        (Key.Z, Keys.A), (Key.X, Keys.B), (Key.Enter, Keys.Start), (Key.Backspace, Keys.Select),
        (Key.A, Keys.L), (Key.S, Keys.R),
    };

    /// <summary>Buttons held by a script (see Main --intents "hold:..."), on top of the keyboard.</summary>
    public uint ScriptKeys { get; set; }

    /// <summary>Raw buttons from the keyboard, passed straight to the game.</summary>
    static uint ReadRawKeys()
    {
        uint keys = 0;
        foreach (var (key, bit) in KeyMap)
            if (Input.IsPhysicalKeyPressed(key)) keys |= bit;
        return keys;
    }

    public override void _PhysicsProcess(double delta)
    {
        if (Host == null) return;
        uint raw = (GetWindow().HasFocus() ? ReadRawKeys() : 0) | ScriptKeys;
        for (int i = 0; i < Speed; i++)
        {
            var r = Host.Step(raw);
            Last = r;
            Presentation.Update(r, Host.Grid);
            foreach (var e in r.Events)
            {
                if (e.Kind == "player_step") continue;
                RecentEvents.AddFirst(e.ToString().Replace("\n", " / "));
                while (RecentEvents.Count > 10) RecentEvents.RemoveLast();
            }
            Stepped?.Invoke(r);
        }
    }

    public override void _UnhandledInput(InputEvent ev)
    {
        if (ev is not InputEventKey { Pressed: true, Echo: false } k) return;
        switch (k.PhysicalKeycode)
        {
            case Key.Space: Submit(Intent.AdvanceText()); break;
            case >= Key.Key0 and <= Key.Key9: Submit(Intent.Choose((int)(k.PhysicalKeycode - Key.Key0))); break;
            case Key.Tab: Speed = Speed == 1 ? 4 : 1; break;
            case Key.F5 when StatePath != null && Host.Core.SaveState() is { } st:
                File.WriteAllBytes(StatePath, st);
                RecentEvents.AddFirst($"saved state {Path.GetFileName(StatePath)}");
                break;
            case Key.F9 when StatePath != null && File.Exists(StatePath):
                Host.LoadState(File.ReadAllBytes(StatePath));
                Presentation.Reset(Host.Snapshot);
                RecentEvents.AddFirst($"loaded state {Path.GetFileName(StatePath)}");
                break;
            default: return;
        }
        GetViewport().SetInputAsHandled();
    }

    public override void _ExitTree() => Host?.Dispose();
}
