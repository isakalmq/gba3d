// Text panel: mode, map, player, intents, dialogue, menu, recent events.
using System.Linq;
using System.Text;
using Emerald.Bridge;
using Godot;

namespace Gba3d;

public partial class Hud : RichTextLabel
{
    public GameSession Session { get; set; } = null!;
    public Main? Main { get; set; }

    static string ModeColor(Mode m) => m switch
    {
        Mode.Overworld => "#50c878", Mode.Script => "#f0c850", Mode.Menu => "#f0a050", Mode.Direct => "#78aaff",
        Mode.Screen => "#e66ee6", _ => "#969696",
    };

    public override void _Ready()
    {
        BbcodeEnabled = true;
        ScrollActive = false;
        FitContent = false;
        MouseFilter = MouseFilterEnum.Ignore;
        AddThemeFontSizeOverride("normal_font_size", 13);
        AddThemeFontSizeOverride("bold_font_size", 13);
    }

    public override void _Process(double delta)
    {
        var s = Session.Snapshot;
        var sb = new StringBuilder();
        sb.Append($"[b][color={ModeColor(s.Mode)}]{s.Mode.ToString().ToUpperInvariant()}[/color][/b]  screen {s.Screen}");
        if (s.Fade.Amount > 0) sb.Append($"  fade {s.Fade.Amount:0.00}");
        if (Session.Speed > 1) sb.Append($"  [color=#f0c850][{Session.Speed}x][/color]");
        if (Session.IsDemo) sb.Append("  [color=#888888](demo: fake game, no ROM)[/color]");
        sb.Append($"\nmap {s.MapName} ({s.MapGroup}.{s.MapNum})   frame {s.Frame}   view {Main?.ViewName ?? "2d"} (F3)");
        if (Main?.PlayerAnimation is { Length: > 0 } anim) sb.Append($"   anim {anim}");
        sb.Append('\n');
        if (s.Player is { } p)
            sb.Append($"player ({p.X},{p.Y}) elev {p.Elevation} facing {p.Facing.ToString().ToLowerInvariant()}" +
                      $"{(p.Moving ? " moving" : "")}{(p.Surfing ? " surf" : "")}{(p.OnBike ? " bike" : "")}\n");
        var cur = Session.Host.Controller.Current;
        sb.Append($"[color=#f0dc50]intent: {(cur?.ToString() ?? "-")}[/color]\n");
        foreach (var it in Session.RecentIntents.Where(i => i.Finished).Take(3))
            sb.Append($"[color=#aaaa8c]  {it}[/color]\n");
        if (s.Text is { } t)
            sb.Append($"[color=white]text: {Escape(t.Shown)}[/color]\n");
        if (s.Menu is { } m)
            sb.Append($"[color=#ffc878]menu {m.Kind}: cursor {m.Cursor} of {m.Min}..{m.Max}  (press 0-9)" +
                      $"{(m.Items.Count > 0 ? "  " + Escape(string.Join(" | ", m.Items)) : "")}[/color]\n");
        if (s.Battle is { } b)
            sb.Append($"[color=#ffa0dc]battle flags 0x{b.TypeFlags:x} action cursor {b.ActionCursor}[/color]\n");
        foreach (var e in Session.RecentEvents.Take(8))
            sb.Append($"[color=#96b4c8]{Escape(e)}[/color]\n");
        sb.Append("[color=#777777]arrows: move  X: run/B  Z: A  Enter: Start  right-click: talk to adjacent\n" +
                  "space: text  0-9: menu  Tab: 4x  F3: 2d/3d  F5/F9: save/load state[/color]");
        Text = sb.ToString();
    }

    static string Escape(string s) => s.Replace("[", "[lb]").Replace("\n", " / ");
}
