// Turns intents ("go here", "talk to NPC 3", "pick option 1") into button presses.
// Mirrors emerald/controller.py. The client says *what*; the controller works out *how*,
// one frame at a time: plan a path, press the d-pad, check the result every frame,
// replan when blocked, and give up cleanly when the game takes control away.
//
// Every intent ends Done or Aborted with a reason, e.g. "arrived", "script" (trainer
// spotted you), "screen:BattleMainCB2" (wild encounter), "blocked", "unreachable",
// "replaced", "user_input".
using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;

namespace Emerald.Bridge;

public enum IntentStatus { Queued, Running, Done, Aborted }

public enum IntentKind { Goto, Face, Interact, AdvanceText, Choose, Press }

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
    public bool Run { get; init; } = true;
    public bool Exact { get; init; }
    public Dir Direction { get; init; }
    public bool UntilClosed { get; init; }
    public int Index { get; init; }
    public uint Buttons { get; init; }
    public int Frames { get; init; } = 1;
    /// <summary>For goto: where an approximate target was snapped to.</summary>
    public (int x, int y)? SnappedTo { get; internal set; }

    // working state (read-only for clients; views may draw Path and Goal)
    public List<Step>? Path { get; internal set; }
    public (int x, int y)? Goal { get; internal set; }
    internal int FramesRun, Stuck, Replans, Wait, TurnWait, SincePress, NoMenu, Moves, Held;
    internal bool Pressed, FinalStep, TapRelease, GoalResolved;
    internal (int x, int y)? LastPos, Expect, Target, Approach;
    internal (int g, int n)? MapId;
    internal HashSet<(int x, int y)> TempBlocked = new();

    Intent(IntentKind kind) => Kind = kind;

    /// <summary>Walk to (x, y) in map coordinates. Unless exact, an unreachable target is snapped
    /// to the nearest reachable tile (an "approximate location").</summary>
    public static Intent GoTo(int x, int y, bool run = true, bool exact = false) =>
        new(IntentKind.Goto) { X = x, Y = y, Run = run, Exact = exact };

    public static Intent Face(Dir direction) => new(IntentKind.Face) { Direction = direction };

    /// <summary>Walk next to an NPC (by local id), face it, press A.</summary>
    public static Intent Interact(int localId, bool run = true) => new(IntentKind.Interact) { LocalId = localId, Run = run };

    /// <summary>Walk next to a tile (sign, PC, item ball...), face it, press A.</summary>
    public static Intent InteractAt(int x, int y, bool run = true) => new(IntentKind.Interact) { X = x, Y = y, Run = run };

    /// <summary>Press A once the text box is ready. With untilClosed, keep going until the box
    /// closes, a menu appears or the script ends (never answers menus).</summary>
    public static Intent AdvanceText(bool untilClosed = false) => new(IntentKind.AdvanceText) { UntilClosed = untilClosed };

    /// <summary>Move the yes/no or multichoice cursor to index and confirm. -1 cancels (B).</summary>
    public static Intent Choose(int index) => new(IntentKind.Choose) { Index = index };

    /// <summary>Raw buttons held for frames, then released.</summary>
    public static Intent Press(uint buttons, int frames = 1) => new(IntentKind.Press) { Buttons = buttons, Frames = frames };

    public override string ToString() => Kind switch
    {
        IntentKind.Goto => $"#{Id} goto ({X},{Y}){(Exact ? " exact" : "")}",
        IntentKind.Face => $"#{Id} face {Direction}",
        IntentKind.Interact => LocalId is int l ? $"#{Id} interact npc {l}" : $"#{Id} interact ({X},{Y})",
        IntentKind.AdvanceText => $"#{Id} advance_text{(UntilClosed ? " until_closed" : "")}",
        IntentKind.Choose => $"#{Id} choose {Index}",
        _ => $"#{Id} press {Buttons:x} x{Frames}",
    } + (Finished ? $" -> {Status.ToString().ToLowerInvariant()} {Reason}" : "");
}

public sealed class Controller
{
    public const int StuckFrames = 40;          // holding a direction this long without moving = blocked
    public const int MaxReplans = 4;
    public const int ScriptStartTimeout = 40;   // frames to wait for a script after pressing A
    public const int MenuStepTimeout = 30;

    static readonly Dictionary<Dir, uint> DirKeys = new()
    {
        [Dir.South] = Keys.Down, [Dir.North] = Keys.Up, [Dir.West] = Keys.Left, [Dir.East] = Keys.Right,
    };

    static bool Allowed(IntentKind k, Mode m) => k switch
    {
        IntentKind.Goto or IntentKind.Face or IntentKind.Interact => m == Mode.Overworld,
        IntentKind.AdvanceText or IntentKind.Choose => m == Mode.Script,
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
    public uint Step(Snapshot? snap, MapGrid? grid)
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
            IntentKind.Goto => StepGoto(it, snap, grid),
            IntentKind.Face => StepFace(it, snap),
            IntentKind.Interact => StepInteract(it, snap, grid),
            IntentKind.AdvanceText => StepAdvanceText(it, snap),
            IntentKind.Choose => StepChoose(it, snap),
            _ => StepPress(it),
        };
    }

    static string ModeName(Mode m) => m.ToString().ToLowerInvariant();

    (IntentStatus status, string reason)? OnModeLeft(Intent it, Snapshot snap)
    {
        if (it.Kind == IntentKind.Interact && it.Pressed && snap.Mode is Mode.Script or Mode.Screen or Mode.Transition)
            return (IntentStatus.Done, $"started:{ModeName(snap.Mode)}");
        if (it.Kind == IntentKind.Goto && snap.Mode == Mode.Transition && it.FinalStep)
            return (IntentStatus.Done, "warped");
        if (it.Kind is IntentKind.AdvanceText or IntentKind.Choose && it.Pressed)
            return (IntentStatus.Done, $"closed:{ModeName(snap.Mode)}");
        if (snap.Mode == Mode.Transition && it.FramesRun < 2 && it.Kind != IntentKind.Goto)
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

    // -- walking ------------------------------------------------------------------
    static HashSet<(int x, int y)> BlockedTiles(Snapshot snap, IEnumerable<(int x, int y)>? extra = null)
    {
        var tiles = new HashSet<(int x, int y)>(extra ?? Enumerable.Empty<(int, int)>());
        foreach (var o in snap.Objects)
        {
            if (o.IsPlayer) continue;
            tiles.Add((o.X, o.Y));
            if (o.Moving) tiles.Add((o.PrevX, o.PrevY));
        }
        return tiles;
    }

    static bool Plan(Intent it, Snapshot snap, MapGrid grid, (int x, int y) goal)
    {
        var p = snap.Player!;
        var path = grid.FindPath((p.X, p.Y), p.Elevation, goal, p.Surfing, BlockedTiles(snap, it.TempBlocked))
                   // NPCs may stand in a corridor: plan through them and let replanning sort it out
                   ?? grid.FindPath((p.X, p.Y), p.Elevation, goal, p.Surfing, it.TempBlocked);
        it.Path = path;
        it.Stuck = 0;
        return path != null;
    }

    abstract record WalkResult;
    sealed record Keys_(uint Keys) : WalkResult;
    sealed record Arrived : WalkResult;
    sealed record Failed(string Reason) : WalkResult;

    WalkResult Walk(Intent it, Snapshot snap, MapGrid grid, (int x, int y) goal)
    {
        var p = snap.Player!;
        var pos = (p.X, p.Y);

        // Crossed into a connected map: the game shifted coordinates. Shift the goal too.
        var mapId = (snap.MapGroup, snap.MapNum);
        if (it.MapId is { } prevMap && prevMap != mapId)
        {
            if (it.Expect is { } exp)
            {
                goal = (goal.x + pos.Item1 - exp.x, goal.y + pos.Item2 - exp.y);
                if (it.Kind == IntentKind.Goto) it.Goal = goal; else it.Approach = goal;
            }
            it.Path = null;
        }
        it.MapId = mapId;

        // The game moves currentCoords to the destination when a step *starts*, so a position
        // change means "a step began". Consume the path up to the new tile, or replan if we
        // ended up somewhere unexpected (forced movement, shoves).
        if (it.LastPos != pos)
        {
            if (it.Path != null)
            {
                int idx = it.Path.FindIndex(s => (s.X, s.Y) == pos);
                if (idx >= 0) it.Path.RemoveRange(0, idx + 1);
                else if (it.LastPos != null) it.Path = null;
            }
            it.Stuck = 0;
            it.LastPos = pos;
        }
        if (pos == goal) return p.Moving ? new Keys_(0) : new Arrived();
        if (it.Path == null && !Plan(it, snap, grid, goal)) return new Failed("unreachable");
        if (it.Path!.Count == 0) return ReplanOrFail(it, snap, grid, goal, "lost");

        var next = it.Path[0];
        if (BlockedTiles(snap).Contains((next.X, next.Y)) && !p.Moving)
        {
            if ((next.X, next.Y) == goal)
                return ++it.Wait > 120 ? new Failed("goal_occupied") : new Keys_(0);
            return ReplanOrFail(it, snap, grid, goal, "npc", (next.X, next.Y));
        }
        if (!p.Moving && ++it.Stuck > StuckFrames)
            return ReplanOrFail(it, snap, grid, goal, "blocked", (next.X, next.Y));
        it.Expect = (next.X, next.Y);
        it.FinalStep = it.Path.Count == 1;
        uint keys = DirKeys[next.Direction];
        if (it.Run && p.HasRunningShoes && !p.Surfing && !next.Jump) keys |= Keys.B;
        return new Keys_(keys);
    }

    static WalkResult ReplanOrFail(Intent it, Snapshot snap, MapGrid grid, (int x, int y) goal, string why,
                                   (int x, int y)? bump = null)
    {
        if (++it.Replans > MaxReplans) return new Failed(why == "lost" ? "lost" : "blocked");
        if (bump is { } b && why == "blocked") it.TempBlocked.Add(b);
        return Plan(it, snap, grid, goal) ? new Keys_(0) : new Failed("unreachable");
    }

    uint StepGoto(Intent it, Snapshot snap, MapGrid? grid)
    {
        if (grid == null || snap.Player is not { } p) return 0;
        if (!it.GoalResolved)
        {
            it.GoalResolved = true;
            if (it.Exact) it.Goal = (it.X, it.Y);
            else
            {
                var blocked = BlockedTiles(snap);
                blocked.Remove((it.X, it.Y));
                it.Goal = grid.NearestReachable((p.X, p.Y), p.Elevation, (it.X, it.Y), p.Surfing, blocked);
                it.SnappedTo = it.Goal;
            }
        }
        if (it.Goal is not { } goal)
        {
            Finish(it, IntentStatus.Aborted, "unreachable");
            return 0;
        }
        switch (Walk(it, snap, grid, goal))
        {
            case Arrived: Finish(it, IntentStatus.Done, "arrived"); return 0;
            case Failed f: Finish(it, IntentStatus.Aborted, f.Reason); return 0;
            case Keys_ k: return k.Keys;
        }
        return 0;
    }

    // -- face -------------------------------------------------------------------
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

    // -- interact ---------------------------------------------------------------
    uint StepInteract(Intent it, Snapshot snap, MapGrid? grid)
    {
        if (grid == null || snap.Player is not { } p) return 0;
        if (it.Pressed)
        {
            // Wait for the script to start; re-press A in case the press landed on a frame
            // where the game wasn't reading field input.
            if (++it.SincePress > ScriptStartTimeout) { Finish(it, IntentStatus.Aborted, "nothing_happened"); return 0; }
            return it.SincePress % 10 == 0 ? Keys.A : 0;
        }

        (int x, int y) target;
        if (it.LocalId is int id)
        {
            if (snap.ObjectByLocalId(id) is not { } obj) { Finish(it, IntentStatus.Aborted, "no_such_object"); return 0; }
            target = (obj.X, obj.Y);
        }
        else target = (it.X, it.Y);

        int dx = target.x - p.X, dy = target.y - p.Y;
        if (Math.Abs(dx) + Math.Abs(dy) == 1 && !p.Moving)
        {
            var keys = Turn(it, p, G.FromVec(dx, dy));
            if (keys != null) return keys.Value;
            it.Pressed = true;
            return Keys.A;
        }

        // Walk to the best tile next to the target; re-pick if the target moves.
        if (it.Target != target || it.Approach == null)
        {
            it.Target = target;
            var blocked = BlockedTiles(snap);
            blocked.Remove((p.X, p.Y));
            (int len, (int x, int y) t)? best = null;
            foreach (var d in G.Dirs)
            {
                var (vx, vy) = G.Vec(d);
                var t = (target.x + vx, target.y + vy);
                if (blocked.Contains(t)) continue;
                var path = grid.FindPath((p.X, p.Y), p.Elevation, t, p.Surfing, blocked);
                if (path != null && (best == null || path.Count < best.Value.len)) best = (path.Count, t);
            }
            if (best == null) { Finish(it, IntentStatus.Aborted, "unreachable"); return 0; }
            it.Approach = best.Value.t;
            it.Goal = it.Approach;
            it.Path = null;
            it.Replans = 0;
        }
        switch (Walk(it, snap, grid, it.Approach!.Value))
        {
            case Arrived:
                if (Math.Abs(target.x - p.X) + Math.Abs(target.y - p.Y) != 1) it.Approach = null;
                return 0;
            case Failed f: Finish(it, IntentStatus.Aborted, f.Reason); return 0;
            case Keys_ k: return k.Keys;
        }
        return 0;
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
