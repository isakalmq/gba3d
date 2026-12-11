// Plays the real game from boot the way a person would: mashes through the intro, walks with
// held d-pad keys along a path found on the map grid, and clicks through scripts. Used to
// reach the game states the real-ROM tests start from (see RomStates).
using System;
using System.Collections.Generic;
using System.Linq;
using Emerald.Bridge;

namespace Emerald.Bridge.Tests;

public sealed class RomPlay(EmeraldHost host)
{
    public EmeraldHost Host { get; } = host;
    public Snapshot S => Host.Snapshot;
    public List<string> Log { get; } = new();

    public void Fail(string why) =>
        throw new InvalidOperationException($"{why} (frame {S.Frame}, {S.Mode} {S.Screen} {S.MapName} " +
            $"{(S.Player is { } p ? $"({p.X},{p.Y})" : "")}, text '{S.Text?.Box()}')\n" + string.Join("\n", Log.TakeLast(20)));

    void Note(string what) => Log.Add($"{S.Frame}: {what} [{S.Mode} {S.MapName}]");

    /// <summary>The player can walk: overworld mode with nothing running, for a few frames in a row.</summary>
    public bool Free => S.Mode == Mode.Overworld && !S.ScriptRunning && !S.FieldLocked && S.Player is { Moving: false };

    public void Frames(int n, uint keys = 0)
    {
        for (int i = 0; i < n; i++) Host.Step(keys);
    }

    /// <summary>Tap A (4 frames on, 4 off) until <paramref name="done"/> holds.</summary>
    public void MashUntil(Func<Snapshot, bool> done, int maxFrames, string what)
    {
        for (int f = 0; f < maxFrames; f++)
        {
            if (done(S)) return;
            Host.Step((f / 4) % 2 == 0 ? Keys.A : 0);
        }
        Fail($"timed out waiting for {what}");
    }

    /// <summary>Click through whatever the game is doing (text, cutscenes, yes/no: the default,
    /// usually YES) until the player can walk again, and stays able to for a moment.</summary>
    public void Settle(int maxFrames = 6000)
    {
        int free = 0;
        for (int f = 0; f < maxFrames; f++)
        {
            if (Free) { if (++free >= 20) return; Host.Step(0); continue; }
            free = 0;
            Host.Step((f / 4) % 2 == 0 ? Keys.A : 0);
        }
        Fail("timed out waiting for the player to be free");
    }

    /// <summary>Boot and mash through the title screen, the professor's speech (default
    /// gender and name) and the truck ride, to the player standing in the truck.</summary>
    public void NewGame()
    {
        MashUntil(s => s.Mode == Mode.Overworld && s.MapName == "INSIDE_OF_TRUCK", 20000, "the truck");
        Settle();
        Note("new game");
    }

    static readonly (Dir dir, uint key, int dx, int dy)[] Steps =
    {
        (Dir.North, Keys.Up, 0, -1), (Dir.South, Keys.Down, 0, 1),
        (Dir.West, Keys.Left, -1, 0), (Dir.East, Keys.Right, 1, 0),
    };

    bool Walkable(int x, int y, (int x, int y) goal)
    {
        var g = Host.Grid!;
        var (w, h) = g.MapBounds;
        if (x < 0 || y < 0 || x >= w || y >= h) return false;
        if ((x, y) == goal) return true;   // a door is entered by walking into it
        if (g.CollisionAt(x, y) != 0) return false;
        string mb = Host.Data.MbNames.GetValueOrDefault(g.BehaviorAtMap(x, y), "");
        if (mb.StartsWith("MB_JUMP_") || mb.Contains("WATER") || mb == "MB_DEEP_SAND") return false;
        if ((x, y) != goal && S.Objects.Any(o => !o.IsPlayer && !o.Invisible && o.X == x && o.Y == y)) return false;
        return true;
    }

    /// <summary>The first step of a shortest walk to (x, y), or null if there is none.</summary>
    (Dir dir, uint key)? NextStep(int x, int y)
    {
        var p = S.Player!;
        var start = (p.X, p.Y);
        var from = new Dictionary<(int, int), (int x, int y)>() { [start] = start };
        var queue = new Queue<(int x, int y)>();
        queue.Enqueue(start);
        while (queue.Count > 0)
        {
            var c = queue.Dequeue();
            if (c == (x, y))
            {
                while (from[c] != start) c = from[c];
                var (dx, dy) = (c.x - start.X, c.y - start.Y);
                var s = Steps.First(s => s.dx == dx && s.dy == dy);
                return (s.dir, s.key);
            }
            foreach (var s in Steps)
            {
                var n = (c.x + s.dx, c.y + s.dy);
                if (!from.ContainsKey(n) && Walkable(n.Item1, n.Item2, (x, y))) { from[n] = c; queue.Enqueue(n); }
            }
        }
        return null;
    }

    /// <summary>Walk to (x, y) on the current map, clicking through any script on the way.
    /// Stops early if the map changes.</summary>
    public void WalkTo(int x, int y, int maxSteps = 200)
    {
        string map = S.MapName;
        Note($"walk to ({x},{y})");
        int stuck = 0;
        for (int i = 0; i < maxSteps && stuck < 8; i++)
        {
            if (!Free) Settle();
            if (S.MapName != map) return;
            var p = S.Player!;
            if ((p.X, p.Y) == (x, y)) return;
            var step = NextStep(x, y);
            if (step == null) Fail($"no path to ({x},{y})");
            Step(step!.Value.key);
            var q = S.Player;
            // a turn in place is progress once; a script pushing the player back is not
            stuck = q != null && (q.X, q.Y) == (p.X, p.Y) && q.Facing == p.Facing ? stuck + 1 : 0;
            if (q != null && (q.X, q.Y) == (p.X, p.Y) && q.Facing != p.Facing) stuck++;
        }
        Fail($"never reached ({x},{y})");
    }

    /// <summary>Hold a direction until the player has moved a tile, turned, or the game took
    /// over (a warp, a script).</summary>
    public void Step(uint key)
    {
        var p = S.Player!;
        var at = (p.X, p.Y, p.Facing, S.MapName);
        for (int f = 0; f < 40; f++)
        {
            Host.Step(key);
            var q = S.Player;
            if (q == null || S.Mode != Mode.Overworld || (q.X, q.Y, q.Facing, S.MapName) != at) break;
        }
        Host.Step(0);   // release
        for (int f = 0; f < 60 && !(Free || S.Mode != Mode.Overworld); f++) Host.Step(0);
    }

    /// <summary>Walk to the nearest tile on the map's edge that way, then across the map
    /// connection there until the map is <paramref name="to"/>.</summary>
    public void Cross(uint key, string to)
    {
        Note($"cross to {to}");
        if (!Free) Settle();
        var (dx, dy) = Steps.First(s => s.key == key) is var s ? (s.dx, s.dy) : (0, 0);
        var (w, h) = Host.Grid!.MapBounds;
        var g = Host.Grid!;
        // the map buffer holds a margin of the connected map, so the tile beyond the edge can be checked too
        bool OnEdge((int x, int y) c) => (dx, dy) switch
        {
            (0, -1) => c.y == 0, (0, 1) => c.y == h - 1, (-1, 0) => c.x == 0, _ => c.x == w - 1,
        } && g.DefinedAt(c.x + dx, c.y + dy) && g.CollisionAt(c.x + dx, c.y + dy) == 0;
        var p = S.Player!;
        (int x, int y) edge = Reachable((p.X, p.Y)).FirstOrDefault(OnEdge, (-1, -1));
        if (edge == (-1, -1)) Fail($"no way to the edge toward {to}");
        WalkTo(edge.x, edge.y);
        for (int i = 0; i < 10 && S.MapName != to; i++)
        {
            if (!Free) Settle();
            if (S.MapName != to) Step(key);
        }
        if (S.MapName != to) Fail($"never reached {to}");
        Settle();
    }

    /// <summary>Tiles reachable on foot from <paramref name="start"/>, nearest first.</summary>
    IEnumerable<(int x, int y)> Reachable((int x, int y) start)
    {
        var seen = new HashSet<(int, int)> { start };
        var queue = new Queue<(int x, int y)>();
        queue.Enqueue(start);
        while (queue.Count > 0)
        {
            var c = queue.Dequeue();
            yield return c;
            foreach (var s in Steps)
            {
                var n = (c.x + s.dx, c.y + s.dy);
                if (Walkable(n.Item1, n.Item2, (-1, -1)) && seen.Add(n)) queue.Enqueue(n);
            }
        }
    }

    /// <summary>Walk onto (x, y), then hold <paramref name="dir"/> into the warp there until
    /// the next map is loaded and the player can walk in it.</summary>
    public void Warp(int x, int y, uint dir, string? to = null)
    {
        string map = S.MapName;
        WalkTo(x, y);
        // some warps fire on stepping onto them, doors and exit mats on walking into them
        int tries = 0;
        for (int f = 0; f < 600 && S.MapName == map; f++)
        {
            if (Free && tries++ < 5) Step(dir);
            else Host.Step(0);
        }
        if (S.MapName == map) Fail($"no warp at ({x},{y})");
        Settle();
        if (to != null && S.MapName != to) Fail($"expected {to}");
        Note($"warped to {S.MapName}");
    }

    /// <summary>Set the wall clock at (x, y) (the start of a new game asks for it): confirm the
    /// time shown, then answer YES to "Is this the correct time?", whose cursor starts on NO.</summary>
    public void SetClock(int x, int y)
    {
        Host.RawKeys = 0;
        Host.RunIntent(Intent.InteractAt(x, y));
        MashUntil(s => s.Mode == Mode.Screen, 2000, "the clock screen");
        Frames(60);
        Frames(4, Keys.A); Frames(60);      // confirm the time
        Frames(4, Keys.Up); Frames(10);     // NO -> YES
        Frames(4, Keys.A);
        Settle();
        Note("clock set");
    }

    /// <summary>Turn the player toward <paramref name="key"/>'s direction without walking.</summary>
    public void Face(uint key)
    {
        Host.RawKeys = 0;
        var r = Host.RunIntent(Intent.Face(Steps.First(s => s.key == key).dir));
        if (r.Status != IntentStatus.Done) Fail($"turning: {r.Reason}");
        Frames(10);
    }

    /// <summary>Face (x, y) next to the player and press A; click through what follows.</summary>
    public void Use(int x, int y)
    {
        Host.RawKeys = 0;
        var r = Host.RunIntent(Intent.InteractAt(x, y));
        if (r.Status != IntentStatus.Done) Fail($"interacting with ({x},{y}): {r.Reason}");
        Settle();
    }

    /// <summary>A pair of side-by-side tall grass tiles reachable on this map, nearest first.</summary>
    public ((int x, int y) a, (int x, int y) b) GrassPair()
    {
        var g = Host.Grid!;
        int grass = Host.Data.Mb["MB_TALL_GRASS"];
        var p = S.Player!;
        foreach (var c in Reachable((p.X, p.Y)))
        {
            if (g.BehaviorAtMap(c.x, c.y) != grass) continue;
            foreach (var s in Steps)
            {
                var n = (c.x + s.dx, c.y + s.dy);
                if (g.BehaviorAtMap(n.Item1, n.Item2) == grass && Walkable(n.Item1, n.Item2, (-1, -1))) return (c, n);
            }
        }
        Fail("no tall grass here");
        return default;
    }

    /// <summary>Walk back and forth in tall grass until <paramref name="count"/> wild battles
    /// have started (each is clicked through: FIGHT, first move, until it ends).</summary>
    public void WildBattles(int count, int maxSteps = 2000)
    {
        string map = S.MapName;
        var (a, b) = GrassPair();
        int battles = 0;
        var target = a;
        for (int i = 0; i < maxSteps && battles < count; i++)
        {
            var p = S.Player!;
            if ((p.X, p.Y) == target) target = target == a ? b : a;
            var step = NextStep(target.x, target.y);
            if (step == null) Fail("lost the grass");
            Step(step!.Value.key);
            if (S.Mode == Mode.Overworld) continue;
            // a battle (or something else) took over: click through it
            bool battle = false;
            for (int f = 0; f < 20000 && !Free; f++)
            {
                battle |= S.Battle != null;
                Host.Step((f / 4) % 2 == 0 ? Keys.A : 0);
            }
            if (battle) { battles++; Note($"wild battle {battles}"); }
            if (S.MapName != map) Fail("left the map during wild battles (whited out?)");
        }
        if (battles < count) Fail($"only {battles} wild battles");
        Settle();
    }
}
