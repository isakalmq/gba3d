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
        var events = Hold(host, Keys.Right, 80);
        Assert.Contains(events, e => e.Kind == "battle_started");
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Mode == Mode.Overworld, 200));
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
        Assert.Contains(f, x => x.Kind == FeatureKind.TallGrass && (x.X, x.Y) == (5, -7));   // Route 101, in the margin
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

        // one tile off and it's no longer that house
        var blocks = (ushort[])g.Blocks.Clone();
        int k = (8 + G.MapOffset) * g.Width + 4 + G.MapOffset;
        blocks[k] = (ushort)(blocks[k] & ~G.GridMetatileMask | 0x210);
        var changed = new MapGrid(blocks, g.Behaviors, g.Width, g.Height, g.Connections, g.Data, g.PrimaryTileset, g.Border);
        var houses = MapFeatures.Find(changed).Where(x => x.Kind == FeatureKind.House).ToList();
        Assert.Equal(new[] { new MapFeature(FeatureKind.House, 13, 4, Mirrored: true) }, houses);
    }

    [Fact]
    public void MapFeaturesFindPokemonCenterMartAndOldaleHouse()
    {
        // the demo's Route 101 has them along its top, north of Littleroot
        var host = new EmeraldHost(FakeEmerald.Demo());
        Until(host, Keys.Up, s => s.MapName == "ROUTE101", new List<FrameResult>(), max: 600);
        var g = host.Grid!;
        var f = MapFeatures.Find(g, margin: 6);
        Assert.Equal(new[] { new MapFeature(FeatureKind.PokemonCenter, 3, 2) }, f.Where(x => x.Kind == FeatureKind.PokemonCenter));
        Assert.Equal(new[] { new MapFeature(FeatureKind.Mart, 8, 2) }, f.Where(x => x.Kind == FeatureKind.Mart));
        Assert.Equal(new[] { new MapFeature(FeatureKind.OldaleHouse, 13, 2) }, f.Where(x => x.Kind == FeatureKind.OldaleHouse));
        Assert.All(new[] { FeatureKind.PokemonCenter, FeatureKind.Mart, FeatureKind.OldaleHouse },
                   k => Assert.Equal((4, 4), MapFeatures.BlockSize(k)));
        Assert.True(MapFeatures.IsBuilding(FeatureKind.Mart));
        Assert.False(MapFeatures.IsBuilding(FeatureKind.Sign));

        // the Center's roof row and bottom corners differ from town to town: any tile matches
        // there; its middle has to match
        var blocks = (ushort[])g.Blocks.Clone();
        int O = G.MapOffset;
        void Set(int x, int y, int mt) { int k = (y + O) * g.Width + x + O; blocks[k] = (ushort)(blocks[k] & ~G.GridMetatileMask | mt); }
        Set(3, 2, 0x282);                                  // Oldale's roof corner, a Petalburg-tileset id
        Set(3, 5, 0x266);                                  // Rustboro's bottom corner
        var changed = new MapGrid(blocks, g.Behaviors, g.Width, g.Height, g.Connections, g.Data, g.PrimaryTileset, g.Border);
        Assert.Contains(MapFeatures.Find(changed), x => x.Kind == FeatureKind.PokemonCenter && (x.X, x.Y) == (3, 2));
        Set(4, 3, 0x210);                                  // but not with its wall changed
        changed = new MapGrid(blocks, g.Behaviors, g.Width, g.Height, g.Connections, g.Data, g.PrimaryTileset, g.Border);
        Assert.DoesNotContain(MapFeatures.Find(changed), x => x.Kind == FeatureKind.PokemonCenter);
    }

    [Fact]
    public void DemoPokemonCenterHasItsOwnRoom()
    {
        // up into Route 101, along to the demo Center's door at (4, 5) and in
        var host = new EmeraldHost(FakeEmerald.Demo());
        var seen = new List<FrameResult>();
        Until(host, Keys.Up, s => s.MapName == "ROUTE101" && s.Player is { Y: 14, Moving: false }, seen, max: 800);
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
        Until(host, Keys.Down, s => s.MapName == "ROUTE101", seen, max: 600);
        Until(host, 0, s => s.Mode == Mode.Overworld && s.Player is { Moving: false }, seen);
        Assert.Equal((4, 6), (host.Snapshot.Player!.X, host.Snapshot.Player.Y));   // out in front of its door
    }

    [Fact]
    public void DemoMartHasItsOwnRoom()
    {
        // up Route 101 along column 7 to row 6, east to below the demo Mart's door and in
        var host = new EmeraldHost(FakeEmerald.Demo());
        var seen = new List<FrameResult>();
        Until(host, Keys.Up, s => s.MapName == "ROUTE101" && s.Player is { Y: 14, Moving: false }, seen, max: 800);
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
        Until(host, Keys.Up, s => s.MapName == "ROUTE101" && s.Player is { Y: 14, Moving: false }, seen, max: 800);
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

        // one tile off (the door) and it's no longer the lab
        var blocks = (ushort[])g.Blocks.Clone();
        int k = (14 + G.MapOffset) * g.Width + 7 + G.MapOffset;
        blocks[k] = (ushort)(blocks[k] & ~G.GridMetatileMask | 0x215);
        var changed = new MapGrid(blocks, g.Behaviors, g.Width, g.Height, g.Connections, g.Data, g.PrimaryTileset, g.Border);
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
