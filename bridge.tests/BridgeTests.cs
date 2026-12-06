// The bridge against FakeEmerald (no ROM needed). The player moves by holding keys
// (raw input), the way a person plays; intents cover talking, text and menus.
using System.Collections.Generic;
using System.Linq;
using Emerald.Bridge;
using Xunit;

namespace Emerald.Bridge.Tests;

public class BridgeTests
{
    static readonly string[] Rows =
    {
        "..........",
        "..####....",
        "..#..#....",
        "..........",
        "vvvvvv....",
        "..........",
        "....~~....",
        "..........",
    };

    static (FakeEmerald fake, EmeraldHost host) Make(string[]? rows = null, (int, int)? start = null,
        FakeNpc[]? npcs = null, (int x, int y, string text)? trigger = null, FakeMapSpec? north = null)
    {
        var spec = new FakeMapSpec { Rows = rows ?? Rows, Npcs = npcs?.ToList() ?? new(), North = north };
        if (trigger is { } t) spec.Triggers[(t.x, t.y)] = t.text;
        var fake = new FakeEmerald(spec, start ?? (0, 0));
        return (fake, new EmeraldHost(fake));
    }

    /// <summary>Hold keys for some frames, then release; returns every event seen.</summary>
    static List<GameEvent> Hold(EmeraldHost host, uint keys, int frames)
    {
        var events = new List<GameEvent>();
        for (int i = 0; i < frames; i++) events.AddRange(host.Step(keys).Events);
        for (int i = 0; i < 20; i++) events.AddRange(host.Step(0).Events);   // let the last step finish
        return events;
    }

    [Fact]
    public void DataHasExpectedSymbols()
    {
        var d = EmeraldData.Load();
        Assert.Equal(0x02037350u, d.Sym["gObjectEvents"]);
        Assert.Equal(0x03005D8Cu, d.Sym["gSaveBlock1Ptr"]);
        Assert.Equal("LITTLEROOT_TOWN", d.MapName(0, 9));
    }

    [Fact]
    public void TextRoundtripAndControlCodes()
    {
        var d = EmeraldData.Load();
        var a = GameText.Encode("Hi PROF.", d);
        var raw = a.Take(a.Length - 1).Concat(new byte[] { 0xFC, 0x01, 0x02, 0xFB }).Concat(GameText.Encode("Bye", d)).ToArray();
        Assert.Equal("Hi PROF.\n\nBye", GameText.Decode(raw, d.Charmap));
        Assert.Equal("Hi", GameText.Decode(raw, d.Charmap, 2));
    }

    [Fact]
    public void SnapshotReadsPlayerNpcsAndMap()
    {
        var (_, host) = Make(npcs: new[] { new FakeNpc(3, 8, 1, Gfx: 7) });
        var s = host.Snapshot;
        Assert.Equal(Mode.Overworld, s.Mode);
        Assert.Equal("LITTLEROOT_TOWN", s.MapName);
        Assert.Equal((0, 0, Dir.South), (s.Player!.X, s.Player.Y, s.Player.Facing));
        Assert.True(s.Player.HasRunningShoes);
        Assert.Equal(0, s.Player.Gender);
        Assert.Equal(1, new EmeraldHost(FakeEmerald.Demo(gender: 1)).Snapshot.Player!.Gender);
        var npc = s.ObjectByLocalId(3)!;
        Assert.Equal((8, 1, 7), (npc.X, npc.Y, npc.GfxId));
        Assert.Equal((10, 8), host.Grid!.MapBounds);
    }

    [Fact]
    public void GridReadsCollisionElevationAndBehavior()
    {
        var (_, host) = Make();
        var g = host.Grid!;
        var d = host.Data;
        Assert.Equal(0, g.CollisionAt(0, 0));
        Assert.Equal(1, g.CollisionAt(2, 1));                       // wall
        Assert.Equal(d.Mb["MB_JUMP_SOUTH"], g.BehaviorAtMap(0, 4));  // ledge
        Assert.Equal(1, g.ElevationAt(4, 6));                       // water
        Assert.Contains(g.BehaviorAtMap(4, 6), d.Surfable);
        Assert.Equal(1, g.CollisionAt(-1, 0));                      // edge with no connection
    }

    [Fact]
    public void RawInputWalksAndReportsSteps()
    {
        var (fake, host) = Make();
        var events = Hold(host, Keys.Right, 40);
        Assert.True(fake.PlayerPos.x >= 2, $"{fake.PlayerPos}");
        Assert.Equal(0, fake.PlayerPos.y);
        Assert.Contains(events, e => e.Kind == "player_step");
        Assert.Equal(Dir.East, host.Snapshot.Player!.Facing);
    }

    /// <summary>Holds Right plus <paramref name="extra"/> over two steps: the frames between the
    /// steps' starts, and whether the snapshot called the second one a run.</summary>
    static (int frames, bool running) TimeOneStep(FakeEmerald fake, EmeraldHost host, uint extra)
    {
        var starts = new List<(int frame, bool running)>();
        int x = fake.PlayerPos.x;
        for (int i = 0; i < 60 && starts.Count < 2; i++)
        {
            host.Step(Keys.Right | extra);
            if (fake.PlayerPos.x != x) { x = fake.PlayerPos.x; starts.Add((i, host.Snapshot.Player!.Running)); }
        }
        Hold(host, 0, 0);   // let the step finish
        Assert.Equal(2, starts.Count);
        return (starts[1].frame - starts[0].frame, starts[1].running);
    }

    [Fact]
    public void RunningOnlyWhereTheGameAllowsIt()
    {
        // outdoors with the shoes, B runs: 8 frames a tile, and the snapshot says so
        var (fake, host) = Make(start: (0, 0));
        Hold(host, Keys.Right, 1);   // turn to face east first
        var run = TimeOneStep(fake, host, Keys.B);
        Assert.Equal((8, true), run);
        Assert.Equal((16, false), TimeOneStep(fake, host, 0));

        // indoors B does nothing: the player walks and the snapshot doesn't claim a run
        var inFake = new FakeEmerald(new FakeMapSpec { Rows = Rows, Indoor = true }, (0, 0));
        var inHost = new EmeraldHost(inFake);
        Hold(inHost, Keys.Right, 1);
        Assert.Equal((16, false), TimeOneStep(inFake, inHost, Keys.B));
    }

    [Fact]
    public void TriggerSwitchesToScriptMode()
    {
        var (_, host) = Make(trigger: (3, 0, "Trainer spotted you!"));
        var events = Hold(host, Keys.Right, 80);
        Assert.Equal(Mode.Script, host.Snapshot.Mode);
        Assert.Equal("Trainer spotted you!", host.Snapshot.Text!.Full);
        Assert.Contains(events, e => e.Kind == "text_opened");
    }

    [Fact]
    public void EncounterSwitchesToScreenModeAndBack()
    {
        var rows = Rows.ToArray();
        rows[0] = "...E......";
        var (_, host) = Make(rows);
        Hold(host, Keys.Right, 80);
        Assert.NotNull(host.RunUntil(r => r.Events.Any(e => e.Kind == "battle_started"), 200));
        Assert.Equal(Mode.Screen, host.Snapshot.Mode);
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Mode == Mode.Overworld, 200));
    }

    static void Field(FieldComposite c, int y, int x, out int srcX, out float weight)
    {
        int i = (y * c.Width + x) * 4;
        srcX = (int)c.Field[i];
        weight = c.Field[i + 3];
    }

    [Fact]
    public void BattleTransitionKeepsTheFieldThroughItsIntro()
    {
        var rows = Rows.ToArray();
        rows[0] = "...E......";
        var (_, host) = Make(rows);
        var intro = new List<Snapshot>();
        for (int i = 0; i < 120 && host.Snapshot.Screen != "CB2_OverworldBasic"; i++) host.Step(Keys.Right);
        intro.Add(host.Snapshot);
        // the intro's grey flashes: still the field, in TRANSITION, with the flash as the fade
        for (int i = 1; i < FakeEmerald.BattleIntroFrames; i++) intro.Add(host.Step(0).Snapshot);
        Assert.All(intro, s => Assert.Equal((Mode.Transition, true), (s.Mode, s.MapLoaded)));
        Assert.All(intro, s => Assert.NotNull(s.Player));
        Assert.Contains(intro, s => s.Fade is { Amount: 1f, R: 90, G: 90, B: 90 });
        // the main effect, a slice: still the field, which the game's screen splits (from its
        // video state) until it's dark; then the GBA screen takes over
        var slice = new List<Snapshot>();
        while (host.Step(0).Snapshot.FieldComposite != null && slice.Count < 100) slice.Add(host.Snapshot);
        Assert.InRange(slice.Count, 10, 60);
        Assert.All(slice, s => Assert.Equal((Mode.Transition, true), (s.Mode, s.MapLoaded)));
        var mid = slice[slice.Count / 2].FieldComposite!;
        // each line gets what the HBlank before it wrote: line 2 an odd line's (scrolled left by
        // X, kept on [0, 240 - X)), line 1 an even line's (scrolled right, kept on [X, 240))
        int X = (int)mid.Field[(2 * 240 + 0) * 4] - 0;
        Assert.InRange(X, 1, 239);
        Field(mid, 2, 0, out var sx, out var w); Assert.Equal((X, 1f), (sx, w));
        Field(mid, 2, 239 - X, out sx, out w); Assert.Equal((239, 1f), (sx, w));
        Field(mid, 2, 240 - X, out _, out w); Assert.Equal(0f, w);
        Assert.Equal(255, mid.Overlay[(2 * 240 + 240 - X) * 4 + 3]);    // the game's own (black) pixel
        Field(mid, 1, X, out sx, out w); Assert.Equal((0, 1f), (sx, w));
        Field(mid, 1, X - 1, out _, out w); Assert.Equal(0f, w);
        Assert.Equal(default, mid.FieldFade);
        // the last frames: nothing of the field left, then the palettes black
        Assert.False(slice[^2].FieldComposite!.FieldVisible);
        Assert.Equal((1f, (byte)0, (byte)0, (byte)0), (slice[^1].FieldComposite!.FieldFade.Amount, slice[^1].FieldComposite!.FieldFade.R, slice[^1].FieldComposite!.FieldFade.G, slice[^1].FieldComposite!.FieldFade.B));
        Assert.Equal((Mode.Screen, false), (host.Snapshot.Mode, host.Snapshot.MapLoaded));
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Battle != null, 100));
    }

    [Fact]
    public void InteractTalksToAdjacentNpcAndYesNo()
    {
        var (fake, host) = Make(npcs: new[] { new FakeNpc(1, 1, 0, Text: "Want a potion?", YesNo: true) });
        var it = host.RunIntent(Intent.Interact(1));                 // turns east first, then A
        Assert.Equal((IntentStatus.Done, "started:script"), (it.Status, it.Reason));
        Assert.Equal(new[] { 1 }, fake.Talked);
        Assert.Equal("Want a potion?", host.Snapshot.Text!.Full);
        Assert.Equal("menu", host.RunIntent(Intent.AdvanceText(untilClosed: true)).Reason);
        Assert.Equal("yesno", host.Snapshot.Menu!.Kind);
        Assert.Equal(new[] { "YES", "NO" }, host.Snapshot.Menu!.Items);
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.Choose(1)).Status);
        Assert.Equal(1, fake.MenuResult);
        Assert.Equal(Mode.Overworld, host.Snapshot.Mode);
    }

    [Fact]
    public void TextBoxShowsTheCurrentPage()
    {
        TextInfo T(string shown, bool waiting = false) => new("", shown, true, waiting);
        Assert.Equal("Hi the", T("Hi the").Box());
        Assert.Equal("Line one\nLine two", T("Line one\nLine two").Box());
        Assert.Equal("Line two\nLine th", T("Line one\nLine two\nLine th").Box());   // scrolled
        Assert.Equal("", T("Page one\n\n").Box());                                  // cleared
        Assert.Equal("Page one", T("Page one\n\n", waiting: true).Box());           // at the prompt
        Assert.Equal("A\nB", T("A\nB\n", waiting: true).Box());                     // at a scroll prompt
        Assert.Equal("Next", T("Page one\nmore\n\nNext").Box());
        Assert.Equal("Line two", T("Line one\nLine two").Box(lines: 1));
    }

    [Fact]
    public void WindowFrameComesFromTheOptions()
    {
        var (fake, host) = Make();
        Assert.Equal(0, host.Snapshot.WindowFrame);                  // "Type 1", a new game's default
        fake.WindowFrame = 19;
        host.Step(0);
        Assert.Equal(19, host.Snapshot.WindowFrame);
        Assert.Equal(19, fake.WindowFrame);
    }

    [Fact]
    public void TextPrintsPageByPage()
    {
        var (_, host) = Make(npcs: new[] { new FakeNpc(1, 1, 0, Text: "Hello!\nNice day.\fBye.") });
        host.RunIntent(Intent.Interact(1));
        var t = host.Snapshot.Text!;
        Assert.Equal("Hello!\nNice day.\n\nBye.", t.Full);
        Assert.True(t.Printing);
        Assert.True(t.Shown.Length < t.Full.Length);                 // a character a frame
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Text is { Waiting: true }, 60));
        Assert.Equal("Hello!\nNice day.", host.Snapshot.Text!.Box());   // waiting at the page prompt
        host.RunIntent(Intent.AdvanceText());
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Text is { Printing: false }, 60));
        Assert.Equal("Bye.", host.Snapshot.Text!.Box());
        Assert.StartsWith("closed", host.RunIntent(Intent.AdvanceText(untilClosed: true)).Reason);
        Assert.Null(host.Snapshot.Text);
    }

    [Fact]
    public void InteractNeedsAnAdjacentTarget()
    {
        var (fake, host) = Make(npcs: new[] { new FakeNpc(1, 8, 1) });
        var it = host.RunIntent(Intent.Interact(1));
        Assert.Equal((IntentStatus.Aborted, "not_adjacent"), (it.Status, it.Reason));
        Assert.Equal((0, 0), fake.PlayerPos);                        // it never walks
        it = host.RunIntent(Intent.Interact(99));
        Assert.Equal((IntentStatus.Aborted, "no_such_object"), (it.Status, it.Reason));
    }

    [Fact]
    public void ChooseCancelPressesB()
    {
        var (fake, host) = Make(npcs: new[] { new FakeNpc(1, 1, 0, Text: "Sure?", YesNo: true) });
        host.RunIntent(Intent.Interact(1));
        host.RunIntent(Intent.AdvanceText(untilClosed: true));
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.Choose(-1)).Status);
        Assert.Equal(1, fake.MenuResult);
    }

    [Fact]
    public void FaceTurnsWithoutWalkingAndModesAreEnforced()
    {
        var (fake, host) = Make(npcs: new[] { new FakeNpc(1, 1, 0, Text: "Hi") });
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.Face(Dir.East)).Status);
        Assert.Equal(Dir.East, host.Snapshot.Player!.Facing);
        Assert.Equal((0, 0), fake.PlayerPos);
        var it = host.RunIntent(Intent.AdvanceText());
        Assert.Equal((IntentStatus.Aborted, "overworld"), (it.Status, it.Reason));
        host.RunIntent(Intent.Interact(1));
        it = host.RunIntent(Intent.Face(Dir.South));
        Assert.Equal((IntentStatus.Aborted, "script"), (it.Status, it.Reason));
    }

    [Fact]
    public void WalkingNorthCrossesTheMapConnection()
    {
        var north = new FakeMapSpec { Rows = Enumerable.Repeat("..........", 9).ToArray(), Num = 16 };
        var (fake, host) = Make(start: (2, 1), north: north);
        var frames = new List<(Snapshot before, FrameResult r)>();
        for (int i = 0; i < 50; i++) { var before = host.Snapshot; frames.Add((before, host.Step(Keys.Up))); }
        Assert.Equal("ROUTE101", host.Snapshot.MapName);
        Assert.True(fake.PlayerPos.y < 9);

        // the frame the map changed: coordinates moved down by Route 101's height, and the
        // step out of the old map (from y=0 to y=-1 there) is the step from y=9 to y=8 here
        var (prev, cross) = Assert.Single(frames, f => f.r.Events.Any(e => e.Kind == "map_changed"));
        var changed = cross.Events.Single(e => e.Kind == "map_changed");
        Assert.Equal(("connection", 0, 9), ((string)changed.Data["via"], (int)changed.Data["dx"], (int)changed.Data["dy"]));
        Assert.Equal(new MapShift(0, 9), cross.Snapshot.MapShift);
        var p = cross.Snapshot.Objects.Single(o => o.IsPlayer);
        Assert.Equal((2, 0 + 9, 2, -1 + 9), (p.PrevX, p.PrevY, p.X, p.Y));
        Assert.Equal((2, 0), (prev.Player!.X, prev.Player.Y));
        Assert.Equal(Dir.North, p.Facing);
        Assert.All(frames.Where(f => f.r != cross), f => Assert.Null(f.r.Snapshot.MapShift));
    }

    /// <summary>Hold keys until the snapshot satisfies <paramref name="done"/>, recording every frame.</summary>
    static void Until(EmeraldHost host, uint keys, System.Func<Snapshot, bool> done, List<FrameResult> seen, int max = 400)
    {
        for (int i = 0; i < max; i++)
        {
            seen.Add(host.Step(keys));
            if (done(host.Snapshot)) return;
        }
        Assert.Fail($"timed out holding {keys:x}: {host.Snapshot.Mode} {host.Snapshot.Screen} at {host.Snapshot.Player}");
    }

    /// <summary>From the demo's start, walk north out of Littleroot, up the real Route 101 (round
    /// both its ledges, by its east side) and into the Oldale strip north of it.</summary>
    internal static void WalkToOldale(EmeraldHost host, List<FrameResult> seen)
    {
        void Go(uint keys, System.Func<Snapshot, bool> done, int max = 400)
        {
            Until(host, keys, done, seen, max);
            Until(host, 0, s => s.Player is { Moving: false }, seen);
        }
        Go(Keys.Up, s => s.Player is { Y: 2 });                          // town, column 8
        Go(Keys.Right, s => s.Player is { X: 10 });                      // to the gap north
        Go(Keys.Up, s => s.MapName == "ROUTE101" && s.Player is { Y: 14 });
        Go(Keys.Left, s => s.Player is { X: 7 });                        // round the lower ledge
        Go(Keys.Up, s => s.Player is { Y: 12 });
        Go(Keys.Right, s => s.Player is { X: 17 });
        Go(Keys.Up, s => s.Player is { Y: 5 });                          // past the upper ledge's end
        Go(Keys.Left, s => s.Player is { X: 10 });
        Go(Keys.Up, s => s.MapName == "OLDALE_TOWN", max: 600);
    }

    /// <summary>From the demo's start, walk to below Brendan's door and up into it, which
    /// starts the warp.</summary>
    static List<FrameResult> WalkIntoBrendansDoor(EmeraldHost host)
    {
        var seen = new List<FrameResult>();
        Until(host, Keys.Left, s => s.Player is { X: 5 }, seen);
        Until(host, 0, s => s.Player is { Moving: false }, seen);
        Until(host, Keys.Up, s => s.Mode != Mode.Overworld, seen);
        return seen;
    }

    static List<FrameResult> EnterBrendansHouse(EmeraldHost host)
    {
        var seen = WalkIntoBrendansDoor(host);
        Until(host, 0, s => s.Mode == Mode.Overworld, seen);   // the warp plays out by itself
        return seen;
    }

    [Fact]
    public void GridFollowsTheMapAsSoonAsItIsLoaded()
    {
        var host = new EmeraldHost(FakeEmerald.Demo());
        var seen = WalkIntoBrendansDoor(host);
        var town = host.Grid!;
        // the map id changes first (WarpIntoMap), before the map is loaded: keep the old grid
        Until(host, 0, s => s.MapName.EndsWith("HOUSE_1F"), seen);
        Assert.False(host.Snapshot.MapLoaded);
        Assert.Same(town, host.Grid);
        // the first frame the house is loaded it is still fading in, with controls locked,
        // and the grid is already the house's
        Until(host, 0, s => s.MapLoaded, seen);
        Assert.Equal(Mode.Transition, host.Snapshot.Mode);
        Assert.Equal((11, 8), host.Grid!.MapBounds);
        Assert.Equal(host.Data.Mb["MB_SOUTH_ARROW_WARP"], host.Grid.BehaviorAtMap(4, 7));
    }

    [Fact]
    public void DoorWarpLoadsTheMapInTransitionModeAndComesBackOut()
    {
        var host = new EmeraldHost(FakeEmerald.Demo());
        var seen = EnterBrendansHouse(host);
        Assert.Equal("LITTLEROOT_TOWN_BRENDANS_HOUSE_1F", host.Snapshot.MapName);
        Assert.Equal((4, 7, Dir.North), (host.Snapshot.Player!.X, host.Snapshot.Player.Y, host.Snapshot.Player.Facing));
        // the game's map load runs through these callbacks; none of them is a SCREEN
        var screens = seen.Select(r => r.Snapshot.Screen).ToHashSet();
        Assert.Superset(new HashSet<string> { "CB2_LoadMap", "CB2_DoChangeMap", "CB2_LoadMap2" }, screens);
        Assert.DoesNotContain(seen, r => r.Snapshot.Mode == Mode.Screen);
        var changed = seen.SelectMany(r => r.Events).Single(e => e.Kind == "map_changed");
        Assert.Equal("warp", changed.Data["via"]);
        Assert.All(seen, r => Assert.Null(r.Snapshot.MapShift));
        // the game hides the player in the doorway (entering) and while fading in (leaving)
        Assert.Contains(seen, r => r.Snapshot.Objects.Any(o => o.IsPlayer && o.Invisible));
        Assert.False(host.Snapshot.Objects.Single(o => o.IsPlayer).Invisible);

        // back out: walk down on the mat (turning first), arrive in the doorway and step out of it
        seen.Clear();
        Until(host, Keys.Down, s => s.Mode != Mode.Overworld, seen);
        Until(host, 0, s => s.Mode == Mode.Overworld, seen);
        Assert.Equal("LITTLEROOT_TOWN", host.Snapshot.MapName);
        Assert.Equal((5, 9, Dir.South), (host.Snapshot.Player!.X, host.Snapshot.Player.Y, host.Snapshot.Player.Facing));
        Assert.DoesNotContain(seen, r => r.Snapshot.Mode == Mode.Screen);
    }

    [Fact]
    public void StairsLeadUpToBrendansRoomAndBack()
    {
        var host = new EmeraldHost(FakeEmerald.Demo());
        EnterBrendansHouse(host);
        var seen = new List<FrameResult>();
        // up from the mat and across to the stairs at (8, 1), then up them
        Until(host, Keys.Up, s => s.Player is { Y: 1, Moving: false }, seen);
        Until(host, Keys.Right, s => s.Player is { X: 8 }, seen);
        Until(host, 0, s => s.Player is { Moving: false }, seen);
        Until(host, Keys.Up, s => s.Mode != Mode.Overworld, seen);
        Until(host, 0, s => s.Mode == Mode.Overworld, seen);
        Assert.Equal("LITTLEROOT_TOWN_BRENDANS_HOUSE_2F", host.Snapshot.MapName);
        Assert.Equal((9, 8), host.Grid!.MapBounds);
        Assert.Equal((7, 2), (host.Snapshot.Player!.X, host.Snapshot.Player.Y));
        Assert.NotEqual(0, host.Grid.CollisionAt(4, 2));    // the TV
        Assert.Equal(0, host.Grid.CollisionAt(5, 4));       // the rug
        // and back down: onto the stairs, then up into them again
        Until(host, Keys.Up, s => s.Mode != Mode.Overworld, seen);
        Until(host, 0, s => s.Mode == Mode.Overworld, seen);
        Assert.Equal("LITTLEROOT_TOWN_BRENDANS_HOUSE_1F", host.Snapshot.MapName);
        Assert.Equal((8, 2), (host.Snapshot.Player!.X, host.Snapshot.Player.Y));
    }

    [Fact]
    public void MaysHouseIsBrendansMirroredWithItsOwnRoom()
    {
        var host = new EmeraldHost(FakeEmerald.Demo());
        var seen = new List<FrameResult>();
        // from the start, right to below May's door and up into it
        Until(host, Keys.Right, s => s.Player is { X: 14 }, seen);
        Until(host, 0, s => s.Player is { Moving: false }, seen);
        Until(host, Keys.Up, s => s.Mode != Mode.Overworld, seen);
        Until(host, 0, s => s.Mode == Mode.Overworld, seen);
        Assert.Equal("LITTLEROOT_TOWN_MAYS_HOUSE_1F", host.Snapshot.MapName);
        Assert.Equal((6, 7), (host.Snapshot.Player!.X, host.Snapshot.Player.Y));
        Assert.Equal(host.Data.Mb["MB_SOUTH_ARROW_WARP"], host.Grid!.BehaviorAtMap(6, 7));
        // the stairs are at the top left, mirroring Brendan's
        Until(host, Keys.Up, s => s.Player is { Y: 1, Moving: false }, seen);
        Until(host, Keys.Left, s => s.Player is { X: 2 }, seen);
        Until(host, 0, s => s.Player is { Moving: false }, seen);
        Until(host, Keys.Up, s => s.Mode != Mode.Overworld, seen);
        Until(host, 0, s => s.Mode == Mode.Overworld, seen);
        Assert.Equal("LITTLEROOT_TOWN_MAYS_HOUSE_2F", host.Snapshot.MapName);
        Assert.Equal((9, 8), host.Grid!.MapBounds);
        Assert.Equal((1, 2), (host.Snapshot.Player!.X, host.Snapshot.Player.Y));
        Assert.NotEqual(0, host.Grid.CollisionAt(4, 2));    // the TV, mirrored onto the same column
        Assert.NotEqual(0, host.Grid.CollisionAt(7, 4));    // the bed
    }

    [Fact]
    public void ScreenFadeCoversTheWholeWarp()
    {
        var host = new EmeraldHost(FakeEmerald.Demo());
        Assert.Equal(0, host.Snapshot.Fade.Amount);
        var seen = EnterBrendansHouse(host);
        var fades = seen.Select(r => r.Snapshot.Fade.Amount).ToList();
        int changed = seen.FindIndex(r => r.Events.Any(e => e.Kind == "map_changed"));
        int loaded = seen.FindIndex(changed, r => r.Snapshot.MapLoaded);
        // fades out in steps, black from before the map changes until the new map is loaded ...
        var outFrames = fades.Take(changed).SkipWhile(a => a == 0).ToList();
        Assert.Equal(outFrames.OrderBy(a => a), outFrames);
        Assert.Contains(outFrames, a => a is > 0 and < 1);
        Assert.All(fades.Skip(changed - 3).Take(loaded - changed + 4), a => Assert.Equal(1f, a));
        // ... and back in on the new map
        var inFrames = fades.Skip(loaded).ToList();
        Assert.Equal(inFrames.OrderByDescending(a => a), inFrames);
        Assert.Contains(inFrames, a => a is > 0 and < 1);
        Assert.Equal(default, host.Snapshot.Fade);
        Assert.Equal((0, 0, 0), (seen[loaded].Snapshot.Fade.R, seen[loaded].Snapshot.Fade.G, seen[loaded].Snapshot.Fade.B));
    }

    [Fact]
    public void HalfLoadedMapsAreNeverSeen()
    {
        var north = new FakeMapSpec { Rows = Enumerable.Repeat("..........", 9).ToArray(), Num = 16 };
        var (fake, host) = Make(start: (2, 1), north: north);
        bool held = false;
        for (int i = 0; i < 60; i++)
        {
            var before = host.Snapshot;
            var s = host.Step(Keys.Up).Snapshot;
            // the step out of Littleroot loads Route 101 over two frames; the first ends with
            // memory half updated: Route 101 named, the player still at y=-1 on Littleroot's
            // coordinates, the map buffer cleared
            if (SnapshotReader.Read(fake, host.Data) is { MapName: "ROUTE101", Player.Y: -1 } raw)
            {
                Assert.Equal("LITTLEROOT_TOWN", s.MapName);       // the host kept the last snapshot
                Assert.Same(before.Objects, s.Objects);
                Assert.Equal(fake.Frame, s.Frame);                // only the frame number moves on
                held = true;
            }
            var (w, h) = host.Grid!.MapBounds;
            Assert.Equal(s.MapName == "ROUTE101" ? (10, 9) : (10, 8), (w, h));
            Assert.InRange(s.Player!.Y, 0, h - 1);
        }
        Assert.True(held, "the fake never left a frame unfinished");
        Assert.Equal("ROUTE101", host.Snapshot.MapName);
    }

    /// <summary>A core whose game never looks finished with a frame.</summary>
    sealed class NeverFinished(FakeEmerald fake, uint intrCheck) : ICore
    {
        public byte U8(uint a) => fake.U8(a);
        public ushort U16(uint a) => a == intrCheck ? (ushort)1 : fake.U16(a);
        public uint U32(uint a) => fake.U32(a);
        public byte[] Read(uint a, int n) => fake.Read(a, n);
        public void SetKeys(uint keys) => fake.SetKeys(keys);
        public void RunFrame() => fake.RunFrame();
        public uint Frame => fake.Frame;
        public byte[]? VideoRgba() => fake.VideoRgba();
        public void Dispose() => fake.Dispose();
    }

    [Fact]
    public void AGameThatNeverFinishesAFrameIsReadAnyway()
    {
        var fake = new FakeEmerald(new FakeMapSpec { Rows = Rows }, (0, 0));
        var host = new EmeraldHost(new NeverFinished(fake, EmeraldData.Load().Sym["gMain"] + 0x1C));
        var first = host.Snapshot;
        for (int i = 0; i < EmeraldHost.MaxUnfinishedFrames; i++) host.Step(Keys.Right);
        Assert.Same(first.Objects, host.Snapshot.Objects);
        Assert.Equal(first.Frame + EmeraldHost.MaxUnfinishedFrames, host.Snapshot.Frame);
        host.Step(Keys.Right);
        Assert.NotSame(first.Objects, host.Snapshot.Objects);
        Hold(host, Keys.Right, 40);
        Assert.True(host.Snapshot.Player!.X >= 2, $"{host.Snapshot.Player}");
    }

    [Fact]
    public void ReplacementAndEvents()
    {
        var (_, host) = Make(npcs: new[] { new FakeNpc(1, 1, 0, Text: "Yo") });
        var first = host.Submit(Intent.Press(Keys.Select, 30));
        host.Step();
        host.Submit(Intent.Face(Dir.East));
        host.Step();
        Assert.Equal((IntentStatus.Aborted, "replaced"), (first.Status, first.Reason));
        var kinds = new List<string>();
        host.Submit(Intent.Interact(1));
        for (int i = 0; i < 200 && host.Snapshot.Mode != Mode.Script; i++)
            kinds.AddRange(host.Step().Events.Select(e => e.Kind));
        Assert.Contains("text_opened", kinds);
        Assert.Contains("mode_changed", kinds);
    }

    /// <summary>Press Start and wait until the menu takes input.</summary>
    static void OpenStartMenu(EmeraldHost host)
    {
        host.Step(Keys.Start);
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Mode == Mode.Menu, 30));
        host.Step(0);
    }

    [Fact]
    public void StartMenuIsReadAndChosenFrom()
    {
        var (fake, host) = Make();
        OpenStartMenu(host);
        var s = host.Snapshot;
        Assert.Equal((Mode.Menu, "start_menu"), (s.Mode, s.Screen));
        Assert.Equal("start", s.Menu!.Kind);
        Assert.Equal(new[] { "POKéMON", "BAG", "BRENDAN", "SAVE", "OPTION", "EXIT" }, s.Menu.Items);
        Assert.Equal((0, 0, 5), (s.Menu.Cursor, s.Menu.Min, s.Menu.Max));
        host.Step(Keys.Up);                                          // wraps around to EXIT
        host.Step(0);
        Assert.Equal(5, host.Snapshot.Menu!.Cursor);
        host.Step(Keys.B);                                           // B closes it
        host.Step(0);
        Assert.Equal(Mode.Overworld, host.Snapshot.Mode);
        Assert.Null(host.Snapshot.Menu);

        fake.PlayerName = "ALEX";
        OpenStartMenu(host);
        Assert.Equal(5, host.Snapshot.Menu!.Cursor);                 // the game remembers the cursor
        Assert.Equal("ALEX", host.Snapshot.Menu.Items[2]);
        var it = host.RunIntent(Intent.Choose(5));                   // EXIT
        // EXIT's callback closes the menu a frame later (TRANSITION, the menu still up)
        Assert.Equal((IntentStatus.Done, "closed:transition"), (it.Status, it.Reason));
        host.Step(0);
        Assert.Equal(Mode.Overworld, host.Snapshot.Mode);
        Assert.False(fake.StartMenuOpen);
    }

    [Fact]
    public void SavingIsADialogueOverTheField()
    {
        var (fake, host) = Make();
        var d = EmeraldData.Load();
        fake.SetFlag(d.Const["FLAG_BADGE01_GET"]);
        fake.SetFlag(d.Const["FLAG_BADGE01_GET"] + 2);
        fake.SetFlag(d.Const["FLAG_SYS_POKEDEX_GET"]);
        fake.SetCaught(252);                                          // TREECKO, in the Hoenn dex
        fake.SetCaught(263);                                          // ZIGZAGOON
        fake.SetCaught(1);                                            // BULBASAUR, national only
        fake.PlayTime = (3, 7);
        OpenStartMenu(host);
        var seen = new List<Snapshot>();
        host.Submit(Intent.Choose(3));                               // SAVE
        for (int i = 0; i < 200 && host.Snapshot.Menu is not { Kind: "yesno" }; i++) seen.Add(host.Step().Snapshot);
        var s = host.Snapshot;
        Assert.Equal((Mode.Script, "save"), (s.Mode, s.Screen));
        Assert.Equal("Would you like to save the game?", s.Text!.Full);
        Assert.Equal(new[] { "YES", "NO" }, s.Menu!.Items);
        Assert.Equal("LITTLEROOT TOWN", s.SaveInfo!.Location);
        Assert.Equal(new SaveInfoRow[] { new("PLAYER", "BRENDAN"), new("BADGES", "2"), new("POKéDEX", "2"), new("TIME", "3:07") },
                     s.SaveInfo.Rows);
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.Choose(0)).Status);   // YES
        for (int i = 0; i < 400 && host.Snapshot.Mode != Mode.Overworld; i++) seen.Add(host.Step().Snapshot);
        Assert.Equal(Mode.Overworld, host.Snapshot.Mode);
        Assert.Equal(1, fake.Saves);
        Assert.False(fake.StartMenuOpen);
        Assert.DoesNotContain(seen, x => x.Mode == Mode.Screen);
        Assert.Contains(seen, x => x.Text?.Full == "BRENDAN saved the game.");

        // reopened, the menu's first frame still has SaveCallback in gMenuCallback: the menu
        var first = host.Step(Keys.Start).Snapshot;
        for (int i = 0; i < 8 && host.Snapshot.Mode != Mode.Menu; i++) first = host.Step(0).Snapshot;
        Assert.Equal((Mode.Menu, "start"), (first.Mode, first.Menu!.Kind));
        Assert.Null(first.SaveInfo);
    }

    [Fact]
    public void NotSavingGoesBackToTheStartMenu()
    {
        var (fake, host) = Make();
        OpenStartMenu(host);
        host.RunIntent(Intent.Choose(3));
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Menu is { Kind: "yesno" }, 200));
        Assert.Equal(new[] { "PLAYER", "BADGES", "TIME" }, host.Snapshot.SaveInfo!.Rows.Select(r => r.Label));   // no Pokédex yet
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.Choose(1)).Status);   // NO
        host.Step(0);
        Assert.Equal((Mode.Menu, "start"), (host.Snapshot.Mode, host.Snapshot.Menu!.Kind));
        Assert.Null(host.Snapshot.SaveInfo);
        Assert.Null(host.Snapshot.Text);
        Assert.Equal(0, fake.Saves);
    }

    [Fact]
    public void TextStaysUntilTheBoxCloses()
    {
        var (fake, host) = Make(npcs: new[] { new FakeNpc(1, 1, 0, Text: "Hi there.") });
        host.RunIntent(Intent.Interact(1));
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Text is { Printing: false }, 60));
        // as in the game: the box mode is back to hidden once the text is out, but the box
        // stays up until A
        Assert.Equal(0, fake.U8(EmeraldData.Load().Sym["sFieldMessageBoxMode"]));
        Assert.True(fake.DialogueFrameShown);
        for (int i = 0; i < 30; i++) host.Step(0);
        var t = host.Snapshot.Text;
        Assert.NotNull(t);
        Assert.Equal("Hi there.", t!.Box());
        Assert.Equal(Mode.Script, host.Snapshot.Mode);
        host.RunIntent(Intent.AdvanceText());
        host.Step(0);
        Assert.Null(host.Snapshot.Text);
        Assert.False(fake.DialogueFrameShown);
        Assert.Equal(Mode.Overworld, host.Snapshot.Mode);
    }

    [Fact]
    public void OpeningTheStartMenuNeverShowsTheScreen()
    {
        var (_, host) = Make();
        var modes = new List<Mode> { host.Step(Keys.Start).Snapshot.Mode };
        for (int i = 0; i < 20; i++) modes.Add(host.Step(0).Snapshot.Mode);
        // the game builds the menu over a few frames (TRANSITION), then it's open; the frame
        // where Task_ShowStartMenu sets gMenuCallback is open too, not the save dialog's SCREEN
        Assert.DoesNotContain(Mode.Screen, modes);
        int menuAt = modes.IndexOf(Mode.Menu);
        Assert.True(menuAt > 0);
        Assert.All(modes.Take(menuAt), m => Assert.Equal(Mode.Transition, m));
        Assert.All(modes.Skip(menuAt), m => Assert.Equal(Mode.Menu, m));
    }

    [Fact]
    public void ExitClosesTheStartMenuWithoutShowingTheScreen()
    {
        var (_, host) = Make();
        OpenStartMenu(host);
        host.Step(Keys.Up);                                          // EXIT
        host.Step(0);
        var seen = new List<Snapshot> { host.Step(Keys.A).Snapshot };
        for (int i = 0; i < 5; i++) seen.Add(host.Step(0).Snapshot);
        // StartMenuExitCallback waits a frame in gMenuCallback with the menu still up: that's
        // not the save dialog's SCREEN, and the menu stays until it closes
        Assert.DoesNotContain(Mode.Screen, seen.Select(s => s.Mode));
        Assert.Equal((Mode.Transition, "start"), (seen[0].Mode, seen[0].Menu?.Kind));
        Assert.All(seen.Skip(1), s => Assert.Equal(Mode.Overworld, s.Mode));
    }

    [Fact]
    public void ComingBackFromTheBagReopensTheStartMenuWithoutFlicker()
    {
        var (_, host) = Make();
        OpenStartMenu(host);
        host.Step(Keys.Down);                                        // BAG
        host.Step(0);
        host.Step(Keys.A);
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Screen == "CB2_BagMenuRun", 60));
        Assert.Equal(Mode.Screen, host.Snapshot.Mode);

        var seen = new List<Snapshot>();
        seen.Add(host.Step(Keys.B).Snapshot);
        for (int i = 0; i < 80; i++) seen.Add(host.Step(0).Snapshot);
        // from the bag straight to a black load and a fade-in, then the menu: never the
        // overworld, never back to a full screen, and no going back and forth
        var modes = seen.Select(s => s.Mode).ToList();
        Assert.DoesNotContain(Mode.Screen, modes.Skip(1));
        Assert.DoesNotContain(Mode.Overworld, modes);
        int menuAt = modes.IndexOf(Mode.Menu);
        Assert.True(menuAt > 0);
        Assert.All(modes.Skip(menuAt), m => Assert.Equal(Mode.Menu, m));
        Assert.All(modes.Skip(1).Take(menuAt - 1), m => Assert.Equal(Mode.Transition, m));
        // the menu is there as soon as anything of the field shows, as on the GBA
        Assert.All(seen.Where(s => s.Fade.Amount < 1), s => Assert.Equal("start", s.Menu?.Kind));
        Assert.Equal(1, host.Snapshot.Menu!.Cursor);                 // still on BAG
    }

    [Fact]
    public void RawInputCancelsARunningIntent()
    {
        var (_, host) = Make();
        var it = host.Submit(Intent.Press(Keys.Select, 30));
        host.Step();
        host.Step(Keys.Start);
        Assert.Equal((IntentStatus.Aborted, "user_input"), (it.Status, it.Reason));
        host.RawKeys = 0;
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.Press(Keys.Start, 2)).Status);
    }

    [Fact]
    public void MapFeaturesFindTreesFlowersSignsAndGrass()
    {
        var host = new EmeraldHost(FakeEmerald.Demo());
        var g = host.Grid!;
        var f = MapFeatures.Find(g);
        var trees = f.Where(x => x.Kind == FeatureKind.Tree).Select(x => (x.X, x.Y)).ToHashSet();
        Assert.Contains((0, 1), trees);                    // north-west corner tree, trunk on row 1
        Assert.Contains((18, 18), trees);                  // south edge
        Assert.DoesNotContain((1, 1), trees);              // one tree per trunk pair
        Assert.Contains(f, x => x.Kind == FeatureKind.Flowers && (x.X, x.Y) == (0, 7));
        Assert.Contains(f, x => x.Kind == FeatureKind.Sign && (x.X, x.Y) == (6, 15));    // the lab's
        Assert.Contains(f, x => x.Kind == FeatureKind.TallGrass && (x.X, x.Y) == (2, -7));   // Route 101, in the margin
        Assert.DoesNotContain(f, x => x.Kind == FeatureKind.TallGrass && (x.X, x.Y) == (14, 11));   // pond: surf encounters, not grass
        Assert.True(MapFeatures.IsTreeTile(g, 0, 0));
        Assert.False(MapFeatures.IsTreeTile(g, 4, 5));      // a house wall is not a tree
        // the border block (forest) surrounds the map where the buffer is undefined
        var withBorder = MapFeatures.Find(g, margin: 6).Count(x => x.Kind == FeatureKind.Tree);
        Assert.True(withBorder > trees.Count + 20, $"{withBorder} vs {trees.Count}");
    }

    [Fact]
    public void FeaturesNeedTheGeneralTileset()
    {
        var host = new EmeraldHost(FakeEmerald.Demo());
        var g = host.Grid!;
        var indoor = new MapGrid(g.Blocks, g.Behaviors, g.Width, g.Height, g.Connections, g.Data, primaryTileset: 0x08123456, border: g.Border);
        Assert.DoesNotContain(MapFeatures.Find(indoor), x => x.Kind is FeatureKind.Tree or FeatureKind.Flowers
            or FeatureKind.Sign or FeatureKind.House or FeatureKind.Lab);
        // the same metatile ids mean something else in another tileset: no grass tufts on an
        // indoor floor, and no wall left out for a "sign"
        Assert.True(MapFeatures.IsPlainGrass(g, 8, 9));      // the demo's start tile
        Assert.False(MapFeatures.IsPlainGrass(g, 2, 5));     // a house wall
        Assert.False(MapFeatures.IsPlainGrass(indoor, 8, 9));
        Assert.True(MapFeatures.IsSignTile(g, 6, 15));
        Assert.False(MapFeatures.IsSignTile(indoor, 6, 15));
    }

    [Fact]
    public void MapFeaturesFindLittlerootHouses()
    {
        var g = new EmeraldHost(FakeEmerald.Demo()).Grid!;
        var f = MapFeatures.Find(g, margin: 6);
        // Brendan's house (door on the right) and May's, its mirror image
        Assert.Equal(new[] { new MapFeature(FeatureKind.House, 2, 4), new MapFeature(FeatureKind.House, 13, 4, Mirrored: true) },
                     f.Where(x => x.Kind == FeatureKind.House).OrderBy(x => x.X));
        // the signs beside their doors stay signs, as in the game
        Assert.Contains(f, x => x.Kind == FeatureKind.Sign && (x.X, x.Y) == (7, 8));
        Assert.Contains(f, x => x.Kind == FeatureKind.Sign && (x.X, x.Y) == (12, 8));
        Assert.Equal(0, g.CollisionAt(4, 4));                // the roof row is walkable
        Assert.Equal(1, g.CollisionAt(5, 8));                // the door, as in the real map

        // a house is its tiles together, not one exact block: a tile drawn differently is still
        // that house; but with a column of it gone (grass) it isn't a whole house any more
        var blocks = (ushort[])g.Blocks.Clone();
        void Set(int x, int y, int mt) { int k = (y + G.MapOffset) * g.Width + x + G.MapOffset; blocks[k] = (ushort)(blocks[k] & ~G.GridMetatileMask | mt); }
        Set(4, 8, 0x210);
        var changed = new MapGrid(blocks, g.Behaviors, g.Width, g.Height, g.Connections, g.Data, g.PrimaryTileset, g.Border, g.SecondaryTileset);
        Assert.Equal(2, MapFeatures.Find(changed).Count(x => x.Kind == FeatureKind.House));
        for (int y = 4; y <= 8; y++) Set(2, y, FakeEmerald.MtFloor);
        changed = new MapGrid(blocks, g.Behaviors, g.Width, g.Height, g.Connections, g.Data, g.PrimaryTileset, g.Border, g.SecondaryTileset);
        var houses = MapFeatures.Find(changed).Where(x => x.Kind == FeatureKind.House).ToList();
        Assert.Equal(new[] { new MapFeature(FeatureKind.House, 13, 4, Mirrored: true) }, houses);
    }

    // -- ledges ------------------------------------------------------------------------------

    [Fact]
    public void LedgesOfRoute101()
    {
        var g = new EmeraldHost(new FakeEmerald(FakeEmerald.Route101(), (10, 19))).Grid!;
        var ledges = MapFeatures.Find(g).Where(x => x.Kind == FeatureKind.Ledge).ToList();
        var S = Dir.South;
        var expected = new[]
        {
            // the upper ledge: east of x=6 on row 6, west of it on row 7, joined by two corners
            Ledge(6, 6, S, LedgeShape.InnerCorner), Ledge(7, 6, S), Ledge(8, 6, S), Ledge(9, 6, S),
            Ledge(10, 6, S, LedgeShape.EndRight),
            Ledge(2, 7, S, LedgeShape.EndLeft), Ledge(3, 7, S), Ledge(4, 7, S), Ledge(5, 7, S),
            Ledge(6, 7, S, LedgeShape.OuterCorner),
            // the lower ledge
            Ledge(8, 13, S, LedgeShape.EndLeft), Ledge(9, 13, S), Ledge(10, 13, S), Ledge(11, 13, S, LedgeShape.EndRight),
        };
        Assert.Equal(expected, ledges);
        // seen from Littleroot, the lower ledge is in the margin above the town
        var town = MapFeatures.Find(new EmeraldHost(FakeEmerald.Demo()).Grid!).Where(x => x.Kind == FeatureKind.Ledge);
        Assert.Equal(new[] { (8, -7), (9, -7), (10, -7), (11, -7) }, town.Select(x => (x.X, x.Y)));
    }

    static MapFeature Ledge(int x, int y, Dir f, LedgeShape shape = LedgeShape.Straight) =>
        new(FeatureKind.Ledge, x, y, Facing: f, Ledge: shape);

    [Fact]
    public void LedgesJumpOneWayAndCornersDont()
    {
        // down over the upper ledge (8, 6), from (8, 5) to (8, 7)
        var fake = new FakeEmerald(FakeEmerald.Route101(), (8, 5));
        var host = new EmeraldHost(fake);
        Hold(host, Keys.Down, 20);
        Assert.Equal((8, 7), fake.PlayerPos);
        // and not back up
        Hold(host, Keys.Up, 40);
        Assert.Equal((8, 7), fake.PlayerPos);
        // a corner can't be jumped: (6, 6) from above, (6, 7) from the east
        fake = new FakeEmerald(FakeEmerald.Route101(), (6, 5));
        host = new EmeraldHost(fake);
        Hold(host, Keys.Down, 30);
        Assert.Equal((6, 5), fake.PlayerPos);
        fake = new FakeEmerald(FakeEmerald.Route101(), (7, 7));
        host = new EmeraldHost(fake);
        Hold(host, Keys.Left, 30);
        Assert.Equal((7, 7), fake.PlayerPos);
        // sideways ledges jump their own way only
        (fake, host) = Make(new[] { "..>..<.." }, start: (1, 0));
        Hold(host, Keys.Right, 20);
        Assert.Equal((3, 0), fake.PlayerPos);
        Hold(host, Keys.Right, 30);
        Assert.Equal((4, 0), fake.PlayerPos);   // west ledge at (5, 0): no jumping east over it
    }

    [Fact]
    public void LedgeJumpMovesLikeTheGame()
    {
        // As InitJump / UpdateJumpAnim do: the coordinates move onto the ledge tile when the
        // jump starts and on to the landing tile halfway through its 32 frames, and the object's
        // movement action (MOVEMENT_ACTION_JUMP_2_DOWN) says it is a jump the whole time.
        var fake = new FakeEmerald(FakeEmerald.Route101(), (8, 5));
        var host = new EmeraldHost(fake);
        var d = EmeraldData.Load();
        Assert.Equal(Dir.South, d.LedgeJumps[d.MovementActions["JUMP_2_DOWN"]]);
        var seen = new List<(int X, int Y, bool Jumping)> { (8, 5, false) };
        for (int i = 0; i < 50; i++)
        {
            var p = host.Step(i < 4 ? Keys.Down : 0).Snapshot.Objects.Single(o => o.IsPlayer);
            if (seen[^1] != (p.X, p.Y, p.Jumping)) seen.Add((p.X, p.Y, p.Jumping));
        }
        Assert.Equal(new[] { (8, 5, false), (8, 6, true), (8, 7, true), (8, 7, false) }, seen);
    }

    /// <summary>A map grid from rows: '.' open, '#' blocked, 'S'/'N'/'E'/'W' ledges dropping that
    /// way, 'a'/'b'/'c'/'d' the outside corners south-east, north-east, north-west, south-west.</summary>
    static MapGrid LedgeGrid(string[] rows)
    {
        var d = EmeraldData.Load();
        var beh = new Dictionary<char, string>
        {
            ['S'] = "MB_JUMP_SOUTH", ['N'] = "MB_JUMP_NORTH", ['E'] = "MB_JUMP_EAST", ['W'] = "MB_JUMP_WEST",
            ['a'] = "MB_JUMP_SOUTHEAST", ['b'] = "MB_JUMP_NORTHEAST", ['c'] = "MB_JUMP_NORTHWEST", ['d'] = "MB_JUMP_SOUTHWEST",
            ['#'] = "MB_NORMAL", ['.'] = "MB_NORMAL",
        };
        int h = rows.Length, w = rows[0].Length, O = G.MapOffset, bw = w + 2 * O + 1, bh = h + 2 * O;
        var blocks = Enumerable.Repeat((ushort)G.GridUndefined, bw * bh).ToArray();
        var behaviors = new byte[bw * bh];
        for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++)
        {
            int k = (y + O) * bw + x + O;
            char c = rows[y][x];
            blocks[k] = (ushort)(0x001 | (c == '.' ? 0 : 1) << 10 | 3 << 12);
            behaviors[k] = (byte)d.Mb[beh[c]];
        }
        return new MapGrid(blocks, behaviors, bw, bh, 0, d);
    }

    /// <summary>Rows turned a quarter counter-clockwise (south becomes east), ledges with them.</summary>
    static string[] Turn(string[] rows)
    {
        var map = new Dictionary<char, char> { ['S'] = 'E', ['E'] = 'N', ['N'] = 'W', ['W'] = 'S', ['a'] = 'b', ['b'] = 'c', ['c'] = 'd', ['d'] = 'a' };
        int h = rows.Length, w = rows[0].Length;
        var outp = new char[w][];
        for (int i = 0; i < w; i++) outp[i] = new char[h];
        for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++)
            outp[w - 1 - x][y] = map.TryGetValue(rows[y][x], out var c) ? c : rows[y][x];   // (x, y) -> (y, w-1-x)
        return outp.Select(r => new string(r)).ToArray();
    }

    [Fact]
    public void LedgeShapesTurnWithTheLedge()
    {
        // Route 101's upper ledge in small (an inside corner from a plain blocked tile), a ledge
        // that turns around a blocked tile the other way, and a ledge one tile long
        string[] rows =
        {
            ".........",
            "...#SSS..",
            ".SSa.....",
            ".......E.",
            "..S..SS#.",
        };
        var S = Dir.South;
        var expected = new[]
        {
            Ledge(3, 1, S, LedgeShape.InnerCorner), Ledge(4, 1, S), Ledge(5, 1, S), Ledge(6, 1, S, LedgeShape.EndRight),
            Ledge(1, 2, S, LedgeShape.EndLeft), Ledge(2, 2, S), Ledge(3, 2, S, LedgeShape.OuterCorner),
            Ledge(7, 3, Dir.East, LedgeShape.EndRight),
            Ledge(2, 4, S, LedgeShape.Single), Ledge(5, 4, S, LedgeShape.EndLeft), Ledge(6, 4, S),
            Ledge(7, 4, S, LedgeShape.OuterCorner),
        };
        int w = rows[0].Length, h = rows.Length;
        for (int turn = 0; turn < 4; turn++)
        {
            var found = Ledges.Find(LedgeGrid(rows)).OrderBy(f => (f.X, f.Y)).ToList();
            Assert.Equal(expected.OrderBy(f => (f.X, f.Y)), found);
            // the same ledges a quarter turn on: (x, y) -> (y, w-1-x), every facing turned with them
            expected = expected.Select(f => f with { X = f.Y, Y = w - 1 - f.X, Facing = Ledges.Ccw(f.Facing) }).ToArray();
            rows = Turn(rows);
            (w, h) = (h, w);
        }
    }

    [Fact]
    public void MapFeaturesFindPokemonCenterMartAndOldaleHouse()
    {
        // the demo's Oldale strip, north of Route 101, has them along its top
        var host = new EmeraldHost(FakeEmerald.Demo());
        WalkToOldale(host, new List<FrameResult>());
        var g = host.Grid!;
        var f = MapFeatures.Find(g, margin: 6);
        Assert.Equal(new[] { new MapFeature(FeatureKind.PokemonCenter, 3, 2) }, f.Where(x => x.Kind == FeatureKind.PokemonCenter));
        Assert.Equal(new[] { new MapFeature(FeatureKind.Mart, 8, 2) }, f.Where(x => x.Kind == FeatureKind.Mart));
        Assert.Equal(new[] { new MapFeature(FeatureKind.OldaleHouse, 13, 2) }, f.Where(x => x.Kind == FeatureKind.OldaleHouse));
        Assert.All(new[] { FeatureKind.PokemonCenter, FeatureKind.Mart, FeatureKind.OldaleHouse },
                   k => Assert.Equal((4, 4), MapFeatures.BlockSize(k)));
        Assert.True(MapFeatures.IsBuilding(FeatureKind.Mart));
        Assert.False(MapFeatures.IsBuilding(FeatureKind.Sign));

        // the Center's roof row and bottom corners differ from town to town (Oldale's roof is
        // drawn over its path): it is still the Center
        var blocks = (ushort[])g.Blocks.Clone();
        int O = G.MapOffset;
        void Set(int x, int y, int mt) { int k = (y + O) * g.Width + x + O; blocks[k] = (ushort)(blocks[k] & ~G.GridMetatileMask | mt); }
        Set(3, 2, 0x282);                                  // Oldale's roof corner, a Petalburg-tileset id
        Set(3, 5, 0x266);                                  // Rustboro's bottom corner
        var changed = new MapGrid(blocks, g.Behaviors, g.Width, g.Height, g.Connections, g.Data, g.PrimaryTileset, g.Border, g.SecondaryTileset);
        Assert.Contains(MapFeatures.Find(changed), x => x.Kind == FeatureKind.PokemonCenter && (x.X, x.Y) == (3, 2));
        for (int y = 2; y <= 5; y++) Set(6, y, FakeEmerald.MtFloor);   // but not with a column of its walls gone
        changed = new MapGrid(blocks, g.Behaviors, g.Width, g.Height, g.Connections, g.Data, g.PrimaryTileset, g.Border, g.SecondaryTileset);
        Assert.DoesNotContain(MapFeatures.Find(changed), x => x.Kind == FeatureKind.PokemonCenter);
    }

    [Fact]
    public void DemoPokemonCenterHasItsOwnRoom()
    {
        // up into the Oldale strip, along to the demo Center's door at (4, 5) and in
        var host = new EmeraldHost(FakeEmerald.Demo());
        var seen = new List<FrameResult>();
        WalkToOldale(host, seen);
        Until(host, Keys.Up, s => s.Player is { Y: 14, Moving: false }, seen);
        Until(host, Keys.Left, s => s.Player is { X: 4 }, seen);
        Until(host, 0, s => s.Player is { Moving: false }, seen);
        Until(host, Keys.Up, s => s.MapName == "OLDALE_TOWN_POKEMON_CENTER_1F", seen, max: 600);
        Until(host, 0, s => s.Mode == Mode.Overworld, seen);
        // the real layout's size and the nurse behind the counter; the mat leads back out
        Assert.Equal((14, 9), host.Grid!.MapBounds);
        Assert.Equal((7, 8), (host.Snapshot.Player!.X, host.Snapshot.Player.Y));
        Assert.Contains(host.Snapshot.Objects, o => !o.IsPlayer && (o.X, o.Y) == (7, 2));
        Assert.Equal(host.Data.Mb["MB_SOUTH_ARROW_WARP"], host.Grid.BehaviorAtMap(6, 8));
        Assert.Equal(1, host.Grid.CollisionAt(5, 3));          // the counter
        Until(host, Keys.Down, s => s.MapName == "OLDALE_TOWN", seen, max: 600);
        Until(host, 0, s => s.Mode == Mode.Overworld && s.Player is { Moving: false }, seen);
        Assert.Equal((4, 6), (host.Snapshot.Player!.X, host.Snapshot.Player.Y));   // out in front of its door
    }

    [Fact]
    public void DemoMartHasItsOwnRoom()
    {
        // up the Oldale strip along column 7 to row 6, east to below the demo Mart's door and in
        var host = new EmeraldHost(FakeEmerald.Demo());
        var seen = new List<FrameResult>();
        WalkToOldale(host, seen);
        Until(host, Keys.Up, s => s.Player is { Y: 14, Moving: false }, seen);
        Until(host, Keys.Left, s => s.Player is { X: 7 }, seen);
        Until(host, 0, s => s.Player is { Moving: false }, seen);
        Until(host, Keys.Up, s => s.Player is { Y: 6 }, seen);
        Until(host, 0, s => s.Player is { Moving: false }, seen);
        Until(host, Keys.Right, s => s.Player is { X: 9 }, seen);
        Until(host, 0, s => s.Player is { Moving: false }, seen);
        Until(host, Keys.Up, s => s.MapName == "OLDALE_TOWN_MART", seen, max: 600);
        Until(host, 0, s => s.Mode == Mode.Overworld, seen);
        Assert.Equal((11, 8), host.Grid!.MapBounds);
        Assert.Equal((3, 7), (host.Snapshot.Player!.X, host.Snapshot.Player.Y));
        Assert.Contains(host.Snapshot.Objects, o => !o.IsPlayer && (o.X, o.Y) == (1, 3));   // the clerk behind the counter
        Assert.Equal(1, host.Grid.CollisionAt(2, 3));          // the counter
    }

    [Fact]
    public void DemoOldaleHouseHasItsOwnRoom()
    {
        // as to the Mart, then on east along row 6 to below the Oldale house's door
        var host = new EmeraldHost(FakeEmerald.Demo());
        var seen = new List<FrameResult>();
        WalkToOldale(host, seen);
        Until(host, Keys.Up, s => s.Player is { Y: 14, Moving: false }, seen);
        Until(host, Keys.Left, s => s.Player is { X: 7 }, seen);
        Until(host, 0, s => s.Player is { Moving: false }, seen);
        Until(host, Keys.Up, s => s.Player is { Y: 6 }, seen);
        Until(host, 0, s => s.Player is { Moving: false }, seen);
        Until(host, Keys.Right, s => s.Player is { X: 14 }, seen);
        Until(host, 0, s => s.Player is { Moving: false }, seen);
        Until(host, Keys.Up, s => s.MapName == "OLDALE_TOWN_HOUSE1", seen, max: 600);
        Until(host, 0, s => s.Mode == Mode.Overworld, seen);
        Assert.Equal((10, 9), host.Grid!.MapBounds);
        Assert.Equal((3, 8), (host.Snapshot.Player!.X, host.Snapshot.Player.Y));
        Assert.Equal(1, host.Grid.CollisionAt(2, 4));          // the table
    }

    [Fact]
    public void MapFeaturesFindBirchsLab()
    {
        var g = new EmeraldHost(FakeEmerald.Demo()).Grid!;
        var f = MapFeatures.Find(g, margin: 6);
        Assert.Equal(new[] { new MapFeature(FeatureKind.Lab, 3, 10) }, f.Where(x => x.Kind == FeatureKind.Lab));
        Assert.Equal((7, 5), MapFeatures.BlockSize(FeatureKind.Lab));
        Assert.Equal((5, 5), MapFeatures.BlockSize(FeatureKind.House));
        Assert.Equal(0, g.CollisionAt(5, 10));               // the roof row is walkable
        Assert.Equal(1, g.CollisionAt(7, 14));               // the door
        // its sign and flower bed stay ordinary features
        Assert.Contains(f, x => x.Kind == FeatureKind.Sign && (x.X, x.Y) == (6, 15));
        Assert.Contains(f, x => x.Kind == FeatureKind.Flowers && (x.X, x.Y) == (3, 16));
        Assert.DoesNotContain(f, x => x.Kind == FeatureKind.House && x.Y >= 10);

        // the lab is its tiles together: with its door drawn as wall it is still the lab, but
        // not once its last column is gone
        var blocks = (ushort[])g.Blocks.Clone();
        void Set(int x, int y, int mt) { int k = (y + G.MapOffset) * g.Width + x + G.MapOffset; blocks[k] = (ushort)(blocks[k] & ~G.GridMetatileMask | mt); }
        Set(7, 14, 0x215);
        var changed = new MapGrid(blocks, g.Behaviors, g.Width, g.Height, g.Connections, g.Data, g.PrimaryTileset, g.Border, g.SecondaryTileset);
        Assert.Contains(MapFeatures.Find(changed), x => x.Kind == FeatureKind.Lab && (x.X, x.Y) == (3, 10));
        for (int y = 10; y <= 14; y++) Set(9, y, FakeEmerald.MtFloor);
        changed = new MapGrid(blocks, g.Behaviors, g.Width, g.Height, g.Connections, g.Data, g.PrimaryTileset, g.Border, g.SecondaryTileset);
        Assert.DoesNotContain(MapFeatures.Find(changed), x => x.Kind == FeatureKind.Lab);
    }

    [Fact]
    public void DemoRunsAndNpcsWander()
    {
        var host = new EmeraldHost(FakeEmerald.Demo());
        var start = host.Snapshot.ObjectByLocalId(2)!;
        bool moved = false;
        for (int i = 0; i < 1200; i++)
        {
            host.Step();
            var o = host.Snapshot.ObjectByLocalId(2)!;
            moved |= (o.X, o.Y) != (start.X, start.Y);
        }
        Assert.True(moved);
    }
}
