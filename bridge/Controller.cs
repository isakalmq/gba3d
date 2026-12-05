// Turns intents ("talk to the NPC in front of me", "pick option 1") into button presses.
// The player moves with direct input (raw keys, see EmeraldHost.RawKeys); intents cover
// the actions around that. Each runs one frame at a time, checks the result every frame,
// and gives up cleanly when the game takes control away.
//
// Every intent ends Done or Aborted with a reason, e.g. "started:script", "not_adjacent",
// "script", "screen:BattleMainCB2", "replaced", "user_input".
using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;

namespace Emerald.Bridge;

public enum IntentStatus { Queued, Running, Done, Aborted }

public enum IntentKind { Face, Interact, AdvanceText, Choose, Press }

public sealed class Intent
{
    static int _nextId;

    public int Id { get; } = Interlocked.Increment(ref _nextId);
    public IntentKind Kind { get; }
    public IntentStatus Status { get; internal set; } = IntentStatus.Queued;
    public string Reason { get; internal set; } = "";
    public bool Finished => Status is IntentStatus.Done or IntentStatus.Aborted;

    // arguments
    public int X { get; init; }
    public int Y { get; init; }
    public int? LocalId { get; init; }
    public Dir Direction { get; init; }
    public bool UntilClosed { get; init; }
    public int Index { get; init; }
    public uint Buttons { get; init; }
    public int Frames { get; init; } = 1;

    // working state
    internal int FramesRun, TurnWait, SincePress, NoMenu, Moves, Held;
    internal bool Pressed, TapRelease;

    Intent(IntentKind kind) => Kind = kind;

    public static Intent Face(Dir direction) => new(IntentKind.Face) { Direction = direction };

    /// <summary>Talk to an NPC (by local id) standing next to the player: turn to it, press A.</summary>
    public static Intent Interact(int localId) => new(IntentKind.Interact) { LocalId = localId };

    /// <summary>Interact with the tile next to the player (sign, PC, item ball...): turn to it, press A.</summary>
    public static Intent InteractAt(int x, int y) => new(IntentKind.Interact) { X = x, Y = y };

    /// <summary>Press A once the text box is ready. With untilClosed, keep going until the box
    /// closes, a menu appears or the script ends (never answers menus).</summary>
    public static Intent AdvanceText(bool untilClosed = false) => new(IntentKind.AdvanceText) { UntilClosed = untilClosed };

    /// <summary>Move the yes/no or multichoice cursor to index and confirm. -1 cancels (B).</summary>
    public static Intent Choose(int index) => new(IntentKind.Choose) { Index = index };

    /// <summary>Raw buttons held for frames, then released.</summary>
    public static Intent Press(uint buttons, int frames = 1) => new(IntentKind.Press) { Buttons = buttons, Frames = frames };

    public override string ToString() => Kind switch
    {
        IntentKind.Face => $"#{Id} face {Direction}",
        IntentKind.Interact => LocalId is int l ? $"#{Id} interact npc {l}" : $"#{Id} interact ({X},{Y})",
        IntentKind.AdvanceText => $"#{Id} advance_text{(UntilClosed ? " until_closed" : "")}",
        IntentKind.Choose => $"#{Id} choose {Index}",
        _ => $"#{Id} press {Buttons:x} x{Frames}",
    } + (Finished ? $" -> {Status.ToString().ToLowerInvariant()} {Reason}" : "");
}

public sealed class Controller
{
    public const int ScriptStartTimeout = 40;   // frames to wait for a script after pressing A
    public const int MenuStepTimeout = 30;

    static readonly Dictionary<Dir, uint> DirKeys = new()
    {
        [Dir.South] = Keys.Down, [Dir.North] = Keys.Up, [Dir.West] = Keys.Left, [Dir.East] = Keys.Right,
    };

    static bool Allowed(IntentKind k, Mode m) => k switch
    {
        IntentKind.Face or IntentKind.Interact => m == Mode.Overworld,
        IntentKind.AdvanceText => m == Mode.Script,
        IntentKind.Choose => m is Mode.Script or Mode.Menu,
        _ => true,
    };

    public Intent? Current { get; private set; }
    readonly List<Intent> _queue = new();
    readonly List<Intent> _finished = new();

    public Intent Submit(Intent intent, bool replace = true)
    {
        if (replace)
        {
            Cancel("replaced");
            foreach (var q in _queue) { q.Status = IntentStatus.Aborted; q.Reason = "replaced"; _finished.Add(q); }
            _queue.Clear();
        }
        _queue.Add(intent);
        return intent;
    }

    public void Cancel(string reason = "cancelled")
    {
        if (Current is { Finished: false } c) Finish(c, IntentStatus.Aborted, reason);
    }

    public bool Busy => Current != null || _queue.Count > 0;

    void Finish(Intent it, IntentStatus status, string reason = "")
    {
        it.Status = status;
        it.Reason = reason;
        _finished.Add(it);
        if (ReferenceEquals(it, Current)) Current = null;
    }

    public List<Intent> DrainFinished()
    {
        var outp = _finished.ToList();
        _finished.Clear();
        return outp;
    }

    /// <summary>Keys to hold for the next frame.</summary>
    public uint Step(Snapshot? snap)
    {
        if (snap == null) return 0;
        if (Current == null && _queue.Count > 0)
        {
            Current = _queue[0];
            _queue.RemoveAt(0);
            Current.Status = IntentStatus.Running;
        }
        var it = Current;
        if (it == null) return 0;
        it.FramesRun++;

        // The game took control away (or never gave it): abort, unless that was the point.
        if (!Allowed(it.Kind, snap.Mode) && OnModeLeft(it, snap) is { } outcome)
        {
            Finish(it, outcome.status, outcome.reason);
            return 0;
        }
        return it.Kind switch
        {
            IntentKind.Face => StepFace(it, snap),
            IntentKind.Interact => StepInteract(it, snap),
            IntentKind.AdvanceText => StepAdvanceText(it, snap),
            IntentKind.Choose => StepChoose(it, snap),
            _ => StepPress(it),
        };
    }

    static string ModeName(Mode m) => m.ToString().ToLowerInvariant();

    static (IntentStatus status, string reason)? OnModeLeft(Intent it, Snapshot snap)
    {
        if (it.Kind == IntentKind.Interact && it.Pressed && snap.Mode is Mode.Script or Mode.Screen or Mode.Transition)
            return (IntentStatus.Done, $"started:{ModeName(snap.Mode)}");
        if (it.Kind is IntentKind.AdvanceText or IntentKind.Choose && it.Pressed)
            return (IntentStatus.Done, $"closed:{ModeName(snap.Mode)}");
        if (snap.Mode == Mode.Transition && it.FramesRun < 2)
            return null;   // let it settle for a frame
        return (IntentStatus.Aborted, snap.Mode == Mode.Screen ? $"screen:{snap.Screen}" : ModeName(snap.Mode));
    }

    /// <summary>One frame pressed, then one frame released, so the game sees a new press.</summary>
    static uint Tap(Intent it, uint keys)
    {
        if (it.TapRelease) { it.TapRelease = false; return 0; }
        it.TapRelease = true;
        return keys;
    }

    // -- face / interact ------------------------------------------------------------
    /// <summary>Keys to turn toward direction, or null when already facing it.</summary>
    static uint? Turn(Intent it, PlayerInfo p, Dir direction)
    {
        if (p.Facing == direction) return p.Turning ? 0u : null;
        if (p.Moving || p.Turning) return 0;
        // A short tap turns in place; holding longer would walk.
        return ++it.TurnWait % 12 == 1 ? DirKeys[direction] : 0;
    }

    uint StepFace(Intent it, Snapshot snap)
    {
        if (snap.Player is not { } p) return 0;
        var keys = Turn(it, p, it.Direction);
        if (keys == null && !p.Moving && !p.Turning) { Finish(it, IntentStatus.Done); return 0; }
        if (it.TurnWait > 60) { Finish(it, IntentStatus.Aborted, "could_not_turn"); return 0; }
        return keys ?? 0;
    }

    uint StepInteract(Intent it, Snapshot snap)
    {
        if (snap.Player is not { } p) return 0;
        if (it.Pressed)
        {
            // Wait for the script to start; re-press A in case the press landed on a frame
            // where the game wasn't reading field input.
            if (++it.SincePress > ScriptStartTimeout) { Finish(it, IntentStatus.Aborted, "nothing_happened"); return 0; }
            return it.SincePress % 10 == 0 ? Keys.A : 0;
        }
        if (p.Moving) return 0;   // let the current step finish

        (int x, int y) target;
        if (it.LocalId is int id)
        {
            if (snap.ObjectByLocalId(id) is not { } obj) { Finish(it, IntentStatus.Aborted, "no_such_object"); return 0; }
            target = (obj.X, obj.Y);
        }
        else target = (it.X, it.Y);

        int dx = target.x - p.X, dy = target.y - p.Y;
        if (Math.Abs(dx) + Math.Abs(dy) != 1) { Finish(it, IntentStatus.Aborted, "not_adjacent"); return 0; }
        var keys = Turn(it, p, G.FromVec(dx, dy));
        if (keys != null) return keys.Value;
        it.Pressed = true;
        return Keys.A;
    }

    // -- text and menus -----------------------------------------------------------
    uint StepAdvanceText(Intent it, Snapshot snap)
    {
        if (snap.Menu != null) { Finish(it, IntentStatus.Done, "menu"); return 0; }
        if (!it.UntilClosed && it.Pressed && !it.TapRelease) { Finish(it, IntentStatus.Done, "pressed"); return 0; }
        if (it.FramesRun > 60 * 60) { Finish(it, IntentStatus.Aborted, "timeout"); return 0; }
        if (it.UntilClosed && it.Pressed && snap.Text == null && !snap.ScriptRunning) { Finish(it, IntentStatus.Done, "closed"); return 0; }
        uint keys = Tap(it, Keys.A);
        if (keys != 0) it.Pressed = true;
        return keys;
    }

    uint StepChoose(Intent it, Snapshot snap)
    {
        var m = snap.Menu;
        if (it.Pressed)
        {
            if (it.TapRelease) return Tap(it, 0);       // release the confirming button
            Finish(it, IntentStatus.Done, "chosen");
            return 0;
        }
        if (m == null)
        {
            if (++it.NoMenu > MenuStepTimeout) Finish(it, IntentStatus.Aborted, "no_menu");
            return 0;
        }
        uint keys;
        if (it.Index < 0)
        {
            keys = Tap(it, Keys.B);
            if (keys != 0) it.Pressed = true;
            return keys;
        }
        int idx = Math.Clamp(it.Index, m.Min, m.Max);
        if (m.Cursor == idx)
        {
            keys = Tap(it, Keys.A);
            if (keys != 0) it.Pressed = true;
            return keys;
        }
        if (++it.Moves > 4 * (m.Max - m.Min + 2) + MenuStepTimeout) { Finish(it, IntentStatus.Aborted, "cursor_stuck"); return 0; }
        return Tap(it, m.Cursor < idx ? Keys.Down : Keys.Up);
    }

    uint StepPress(Intent it)
    {
        if (it.Held < it.Frames) { it.Held++; return it.Buttons; }
        Finish(it, IntentStatus.Done);
        return 0;
    }
}
