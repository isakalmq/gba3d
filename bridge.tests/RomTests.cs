// The bridge against the real Pokémon Emerald (US) ROM. They pass without checking anything
// unless there is a ROM: EMERALD_ROM, or build/emerald.gba from tools/build_rom.sh.
//
// Each test starts from a state reached by playing a new game (RomStates; the first run
// builds and caches them, which takes a minute or two). Expected positions, sizes and texts
// come from the pokeemerald decomp's map data, not from what the bridge reports.
using System;
using System.Collections.Generic;
using System.Linq;
using Emerald.Bridge;
using Xunit;
using static Emerald.Bridge.Tests.RomStates;

namespace Emerald.Bridge.Tests;

// one emulator at a time: the states are built once, by whichever test needs them first
[CollectionDefinition("rom", DisableParallelization = true)]
public class RomCollection;

[Collection("rom")]
public class RomTests
{
    // -- helpers -------------------------------------------------------------------------------

    /// <summary>Hold keys until <paramref name="done"/> holds, recording every frame.</summary>
    static void Until(EmeraldHost host, uint keys, Func<Snapshot, bool> done, List<FrameResult> seen, int max = 600)
    {
        for (int i = 0; i < max; i++)
        {
            seen.Add(host.Step(keys));
            if (done(host.Snapshot)) return;
        }
        Assert.Fail($"timed out holding {keys:x}: {host.Snapshot.Mode} {host.Snapshot.Screen} {host.Snapshot.MapName} at {host.Snapshot.Player}");
    }

    /// <summary>Walk into a warp the player is facing or standing next to, and wait until the
    /// next map is loaded and the player can move.</summary>
    static List<FrameResult> TakeWarp(EmeraldHost host, uint key)
    {
        var seen = new List<FrameResult>();
        Until(host, key, s => s.Mode != Mode.Overworld, seen);
        Until(host, 0, s => s.Mode == Mode.Overworld, seen);
        return seen;
    }

    static (int X, int Y) Pos(EmeraldHost host) => (host.Snapshot.Player!.X, host.Snapshot.Player.Y);

    static (int X, int Y) SavedPos(EmeraldHost host)
    {
        uint sb1 = host.Core.U32(host.Data.Sym["gSaveBlock1Ptr"]);
        return (host.Core.S16(sb1), host.Core.S16(sb1 + 2));
    }

    static string PlayerName(EmeraldHost host) =>
        GameText.Decode(host.Core.Read(host.Core.U32(host.Data.Sym["gSaveBlock2Ptr"]), 8), host.Data.Charmap);

    static void OpenStartMenu(EmeraldHost host)
    {
        host.Step(Keys.Start);
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Mode == Mode.Menu, 30));
        host.Step(0);
    }

    /// <summary>Frames between the starts of two steps holding Right plus
    /// <paramref name="extra"/>, and whether the snapshot called the second one a run.</summary>
    static (int frames, bool running) TimeOneStep(EmeraldHost host, uint extra)
    {
        var starts = new List<(int frame, bool running)>();
        int x = Pos(host).X;
        for (int i = 0; i < 60 && starts.Count < 2; i++)
        {
            host.Step(Keys.Right | extra);
            if (Pos(host).X != x) { x = Pos(host).X; starts.Add((i, host.Snapshot.Player!.Running)); }
        }
        for (int i = 0; i < 30; i++) host.Step(0);
        Assert.Equal(2, starts.Count);
        return (starts[1].frame - starts[0].frame, starts[1].running);
    }

    static MapFeature Ledge(int x, int y, Dir f, LedgeShape shape = LedgeShape.Straight) =>
        new(FeatureKind.Ledge, x, y, Facing: f, Ledge: shape);

    /// <summary>The single feature of a kind, checked to be the building whose door (from the
    /// decomp's warps) is in its bottom row.</summary>
    static void AssertBuildingWithDoor(IEnumerable<MapFeature> features, FeatureKind kind, int doorX, int doorY)
    {
        var b = Assert.Single(features, f => f.Kind == kind);
        var (w, h) = MapFeatures.BlockSize(kind);
        Assert.InRange(doorX, b.X, b.X + w - 1);
        Assert.Equal(doorY, b.Y + h - 1);
    }

    // -- booting -------------------------------------------------------------------------------

    [Fact]
    public void BootReachesTitleScreen()
    {
        using var host = Boot();
        if (host == null) return;
        // the intro movie runs until a button skips it
        var seen = new HashSet<string>();
        for (int i = 0; i < 60 * 30 && !seen.Contains("CB2_InitTitleScreen"); i++)
            seen.Add(host.Step(i % 60 < 4 ? Keys.A : 0).Snapshot.Screen);
        Assert.Equal(Mode.Screen, host.Snapshot.Mode);
        Assert.Contains("CB2_InitTitleScreen", seen);
    }

    [Fact]
    public void NewGameStartsInTheTruck()
    {
        using var host = Open(State.Truck);
        if (host == null) return;
        var s = host.Snapshot;
        Assert.Equal((Mode.Overworld, "INSIDE_OF_TRUCK"), (s.Mode, s.MapName));
        Assert.Equal((2, 2), Pos(host));                               // where the new game puts you
        Assert.Equal(3, s.Objects.Count(o => o.Gfx == "MOVING_BOX"));
        Assert.Equal(0, s.Player!.Gender);
        Assert.False(s.Player.HasRunningShoes);
        Assert.Equal(0, s.WindowFrame);                                // "Type 1", a new game's default
    }

    // -- Littleroot: snapshot, grid and features ---------------------------------------------

    [Fact]
    public void SnapshotMatchesTheGameInLittleroot()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        var s = host.Snapshot;
        Assert.Equal((Mode.Overworld, "LITTLEROOT_TOWN"), (s.Mode, s.MapName));
        Assert.True(s.MapLoaded);
        Assert.Equal((5, 9, Dir.South), (s.Player!.X, s.Player.Y, s.Player.Facing));
        Assert.Equal(SavedPos(host), Pos(host));
        Assert.False(s.Player.HasRunningShoes);
        var player = s.Objects.Single(o => o.IsPlayer);
        Assert.Equal((5, 9), (player.X, player.Y));
        Assert.Equal(player.Slot, s.Player.ObjectSlot);
        // the town's people (map.json) the game has loaded, those near the camera: the fat man
        // and the boy (the twin, further east, isn't); they wander
        Assert.Equal(new[] { "BOY_2", "FAT_MAN" }, s.Objects.Where(o => !o.IsPlayer).Select(o => o.Gfx).OrderBy(g => g));
        Assert.Equal((20, 20), host.Grid!.MapBounds);
        Assert.Null(s.Text);
        Assert.Null(s.Menu);
        Assert.Equal(default, s.Fade);
    }

    [Fact]
    public void GridMatchesLittleroot()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        var g = host.Grid!;
        Assert.Equal(0, g.CollisionAt(5, 9));                          // where the player stands
        Assert.Equal(1, g.CollisionAt(5, 8));                          // Brendan's door
        Assert.Equal(1, g.CollisionAt(14, 8));                         // May's door
        Assert.Equal(0, g.CollisionAt(4, 4));                          // a roof row is walkable
        Assert.Equal(host.Data.Mb["MB_ANIMATED_DOOR"], g.BehaviorAtMap(5, 8));
        // Route 101 is connected to the north: its south edge is in the buffer above the town
        Assert.True(g.DefinedAt(10, -1));
        Assert.Equal(0, g.CollisionAt(10, -1));
        Assert.Equal(2, g.Connections & 2);
    }

    [Fact]
    public void MapFeaturesFindLittlerootsHousesLabAndSigns()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        var f = MapFeatures.Find(host.Grid!, margin: 6);
        // Brendan's house (door on the right) and May's, its mirror image
        var houses = f.Where(x => x.Kind == FeatureKind.House).OrderBy(x => x.X).ToList();
        Assert.Equal(2, houses.Count);
        Assert.False(houses[0].Mirrored);
        Assert.True(houses[1].Mirrored);
        AssertBuildingWithDoor(houses.Take(1), FeatureKind.House, 5, 8);
        AssertBuildingWithDoor(houses.Skip(1), FeatureKind.House, 14, 8);
        AssertBuildingWithDoor(f, FeatureKind.Lab, 7, 16);
        // the signs (bg_events): both houses', the lab's and the town sign
        foreach (var sign in new[] { (7, 8), (12, 8), (6, 17), (15, 13) })
            Assert.Contains(f, x => x.Kind == FeatureKind.Sign && (x.X, x.Y) == sign);
        Assert.Contains(f, x => x.Kind == FeatureKind.Tree);
        Assert.Contains(f, x => x.Kind == FeatureKind.Flowers);
    }

    [Fact]
    public void LedgesOfRoute101()
    {
        using var host = Open(State.RunningShoes);
        if (host == null) return;
        // seen from Littleroot, Route 101's lower ledge is in the buffer's margin above the town
        var town = MapFeatures.Find(host.Grid!).Where(x => x.Kind == FeatureKind.Ledge);
        Assert.Equal(new[] { (8, -7), (9, -7), (10, -7), (11, -7) }, town.Select(x => (x.X, x.Y)));

        new RomPlay(host).Cross(Keys.Up, "ROUTE101");
        var ledges = MapFeatures.Find(host.Grid!).Where(x => x.Kind == FeatureKind.Ledge).ToList();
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
    }

    // -- talking, text and intents -----------------------------------------------------------

    [Fact]
    public void ReadingTheTownSignPrintsItsText()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        var play = new RomPlay(host);
        play.WalkTo(15, 14);                                           // below the sign at (15, 13)
        var it = host.RunIntent(Intent.InteractAt(15, 13));
        Assert.Equal((IntentStatus.Done, "started:script"), (it.Status, it.Reason));
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Text != null, 60));
        var t = host.Snapshot.Text!;
        Assert.Equal(Mode.Script, host.Snapshot.Mode);
        Assert.Equal("LITTLEROOT TOWN\n“A town that can’t be shaded any hue.”", t.Full);
        Assert.True(t.Printing);
        Assert.True(t.Shown.Length < t.Full.Length);                   // printed a character at a time
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Text is { Printing: false }, 300));
        Assert.Equal(t.Full, host.Snapshot.Text!.Box());
        Assert.StartsWith("closed", host.RunIntent(Intent.AdvanceText(untilClosed: true)).Reason);
        host.Step(0);
        Assert.Null(host.Snapshot.Text);
        Assert.Equal(Mode.Overworld, host.Snapshot.Mode);
    }

    [Fact]
    public void HouseSignNamesThePlayer()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        new RomPlay(host).WalkTo(7, 9);
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.InteractAt(7, 8)).Status);
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Text is { Printing: false }, 300));
        Assert.Equal($"{PlayerName(host)}’s HOUSE", host.Snapshot.Text!.Full);
    }

    [Fact]
    public void TalkingToMomStartsAScript()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        var play = new RomPlay(host);
        play.Warp(5, 8, Keys.Up, "LITTLEROOT_TOWN_BRENDANS_HOUSE_1F");
        var mom = host.Snapshot.Objects.Single(o => o.Gfx == "MOM");
        // stand next to her, on whichever side is free
        var side = new[] { (0, 1), (1, 0), (-1, 0), (0, -1) }.Select(d => (x: mom.X + d.Item1, y: mom.Y + d.Item2))
            .First(c => host.Grid!.CollisionAt(c.x, c.y) == 0);
        play.WalkTo(side.x, side.y);
        var it = host.RunIntent(Intent.Interact(mom.LocalId));
        Assert.Equal((IntentStatus.Done, "started:script"), (it.Status, it.Reason));
        Assert.Equal(Mode.Script, host.Snapshot.Mode);
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Text != null, 60));
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.AdvanceText(untilClosed: true)).Status);
    }

    [Fact]
    public void InteractNeedsAnAdjacentTarget()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        var boy = host.Snapshot.Objects.Single(o => o.Gfx == "BOY_2");   // across town, at (14, 17)
        var it = host.RunIntent(Intent.Interact(boy.LocalId));
        Assert.Equal((IntentStatus.Aborted, "not_adjacent"), (it.Status, it.Reason));
        Assert.Equal((5, 9), Pos(host));                               // it never walks
        it = host.RunIntent(Intent.Interact(99));
        Assert.Equal((IntentStatus.Aborted, "no_such_object"), (it.Status, it.Reason));
    }

    [Fact]
    public void FaceTurnsWithoutWalkingAndModesAreEnforced()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.Face(Dir.East)).Status);
        Assert.Equal(Dir.East, host.Snapshot.Player!.Facing);
        Assert.Equal((5, 9), Pos(host));
        var it = host.RunIntent(Intent.AdvanceText());
        Assert.Equal((IntentStatus.Aborted, "overworld"), (it.Status, it.Reason));
    }

    // -- walking, running and warps ----------------------------------------------------------

    [Fact]
    public void RawInputWalksAndReportsSteps()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        var events = new List<GameEvent>();
        for (int i = 0; i < 40; i++) events.AddRange(host.Step(Keys.Down).Events);
        for (int i = 0; i < 20; i++) events.AddRange(host.Step(0).Events);
        Assert.True(Pos(host).Y >= 11, $"{Pos(host)}");
        Assert.Equal(5, Pos(host).X);
        Assert.Equal(SavedPos(host), Pos(host));
        Assert.Contains(events, e => e.Kind == "player_step");
        Assert.Equal(Dir.South, host.Snapshot.Player!.Facing);
    }

    [Fact]
    public void RunningOnlyWhereTheGameAllowsIt()
    {
        using var host = Open(State.RunningShoes);
        if (host == null) return;
        Assert.True(host.Snapshot.Player!.HasRunningShoes);
        var play = new RomPlay(host);
        // outdoors with the shoes, B runs: 8 frames a tile, and the snapshot says so
        play.WalkTo(8, 11);                                             // open ground east of here
        play.Face(Keys.Right);
        Assert.Equal((8, true), TimeOneStep(host, Keys.B));
        Assert.Equal((16, false), TimeOneStep(host, 0));

        // indoors B does nothing: the player walks and the snapshot doesn't claim a run
        play.Warp(5, 8, Keys.Up, "LITTLEROOT_TOWN_BRENDANS_HOUSE_1F");
        play.WalkTo(5, 7);
        play.Face(Keys.Right);
        Assert.Equal((16, false), TimeOneStep(host, Keys.B));
    }

    [Fact]
    public void WalkingNorthCrossesTheMapConnection()
    {
        using var host = Open(State.RunningShoes);
        if (host == null) return;
        new RomPlay(host).WalkTo(10, 0);
        var frames = new List<(Snapshot before, FrameResult r)>();
        for (int i = 0; i < 60; i++) { var before = host.Snapshot; frames.Add((before, host.Step(Keys.Up))); }
        Assert.Equal("ROUTE101", host.Snapshot.MapName);

        // the frame the map changed: coordinates moved down by Route 101's height (20), and
        // the step out of the old map (y=0 to y=-1 there) is the step from y=20 to y=19 here
        var (prev, cross) = Assert.Single(frames, f => f.r.Events.Any(e => e.Kind == "map_changed"));
        var changed = cross.Events.Single(e => e.Kind == "map_changed");
        Assert.Equal(("connection", 0, 20), ((string)changed.Data["via"], (int)changed.Data["dx"], (int)changed.Data["dy"]));
        Assert.Equal(new MapShift(0, 20), cross.Snapshot.MapShift);
        var p = cross.Snapshot.Objects.Single(o => o.IsPlayer);
        Assert.Equal((10, 0 + 20, 10, -1 + 20), (p.PrevX, p.PrevY, p.X, p.Y));
        Assert.Equal((10, 0), (prev.Player!.X, prev.Player.Y));
        Assert.Equal(Dir.North, p.Facing);
        Assert.All(frames.Where(f => f.r != cross), f => Assert.Null(f.r.Snapshot.MapShift));
        // and no snapshot ever had the player off the map it names
        Assert.All(frames, f => Assert.InRange(f.r.Snapshot.Player!.Y, 0, 19));   // both maps are 20 tall
        Assert.Equal(SavedPos(host), Pos(host));
    }

    [Fact]
    public void DoorWarpLoadsTheMapInTransitionModeAndComesBackOut()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        var seen = TakeWarp(host, Keys.Up);                            // into the door at (5, 8)
        Assert.Equal("LITTLEROOT_TOWN_BRENDANS_HOUSE_1F", host.Snapshot.MapName);
        // the door's warp leads to the house's warp 1, the mat at (8, 8)
        Assert.Equal((8, 8, Dir.North), (host.Snapshot.Player!.X, host.Snapshot.Player.Y, host.Snapshot.Player.Facing));
        Assert.Equal((11, 9), host.Grid!.MapBounds);
        // the game's map load runs through these callbacks; none of them is a SCREEN
        var screens = seen.Select(r => r.Snapshot.Screen).ToHashSet();
        Assert.Superset(new HashSet<string> { "CB2_LoadMap", "CB2_DoChangeMap", "CB2_LoadMap2" }, screens);
        Assert.DoesNotContain(seen, r => r.Snapshot.Mode == Mode.Screen);
        var changed = seen.SelectMany(r => r.Events).Single(e => e.Kind == "map_changed");
        Assert.Equal("warp", changed.Data["via"]);
        Assert.All(seen, r => Assert.Null(r.Snapshot.MapShift));
        // the game hides the player in the doorway
        Assert.Contains(seen, r => r.Snapshot.Objects.Any(o => o.IsPlayer && o.Invisible));
        Assert.False(host.Snapshot.Objects.Single(o => o.IsPlayer).Invisible);

        // back out: down on the mat, out of the doorway, below the door again
        seen = TakeWarp(host, Keys.Down);
        Assert.Equal("LITTLEROOT_TOWN", host.Snapshot.MapName);
        Assert.Equal((5, 9, Dir.South), (host.Snapshot.Player!.X, host.Snapshot.Player.Y, host.Snapshot.Player.Facing));
        Assert.DoesNotContain(seen, r => r.Snapshot.Mode == Mode.Screen);
    }

    [Fact]
    public void GridFollowsTheMapAsSoonAsItIsLoaded()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        var seen = new List<FrameResult>();
        Until(host, Keys.Up, s => s.Mode != Mode.Overworld, seen);
        var town = host.Grid!;
        // the map id changes first, before the map is loaded: keep the old grid
        Until(host, 0, s => s.MapName.EndsWith("HOUSE_1F"), seen);
        Assert.False(host.Snapshot.MapLoaded);
        Assert.Same(town, host.Grid);
        // the first frame the house is loaded it is still fading in, with controls locked,
        // and the grid is already the house's
        Until(host, 0, s => s.MapLoaded, seen);
        Assert.Equal(Mode.Transition, host.Snapshot.Mode);
        Assert.Equal((11, 9), host.Grid!.MapBounds);
        Assert.Equal(host.Data.Mb["MB_SOUTH_ARROW_WARP"], host.Grid.BehaviorAtMap(8, 8));
        Assert.Equal(host.Data.Mb["MB_SOUTH_ARROW_WARP"], host.Grid.BehaviorAtMap(9, 8));
    }

    [Fact]
    public void ScreenFadeCoversTheWholeWarp()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        Assert.Equal(0, host.Snapshot.Fade.Amount);
        var seen = TakeWarp(host, Keys.Up);
        var fades = seen.Select(r => r.Snapshot.Fade.Amount).ToList();
        int changed = seen.FindIndex(r => r.Events.Any(e => e.Kind == "map_changed"));
        int loaded = seen.FindIndex(changed, r => r.Snapshot.MapLoaded);
        // fades out in steps, black from before the map changes until the new map is loaded ...
        var outFrames = fades.Take(changed).SkipWhile(a => a == 0).ToList();
        Assert.Equal(outFrames.OrderBy(a => a), outFrames);
        Assert.Contains(outFrames, a => a is > 0 and < 1);
        Assert.All(fades.Skip(changed).Take(loaded - changed + 1), a => Assert.Equal(1f, a));
        // ... and back in on the new map
        var inFrames = fades.Skip(loaded).ToList();
        Assert.Equal(inFrames.OrderByDescending(a => a), inFrames);
        Assert.Contains(inFrames, a => a is > 0 and < 1);
        Assert.Equal(default, host.Snapshot.Fade);
        Assert.Equal((0, 0, 0), (seen[loaded].Snapshot.Fade.R, seen[loaded].Snapshot.Fade.G, seen[loaded].Snapshot.Fade.B));
    }

    [Fact]
    public void StairsLeadUpToBrendansRoomAndBack()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        var play = new RomPlay(host);
        play.Warp(5, 8, Keys.Up, "LITTLEROOT_TOWN_BRENDANS_HOUSE_1F");
        play.WalkTo(8, 3);                                              // below the stairs at (8, 2)
        TakeWarp(host, Keys.Up);
        Assert.Equal("LITTLEROOT_TOWN_BRENDANS_HOUSE_2F", host.Snapshot.MapName);
        Assert.Equal((9, 8), host.Grid!.MapBounds);
        // the stairs lead to the room's warp at (7, 1), and the player walks off them
        Assert.Equal((7, 2), Pos(host));
        Assert.NotEqual(0, host.Grid.CollisionAt(5, 1));                // the wall clock
        // and back down: up into the stairs again, to the 1F stairs' warp
        TakeWarp(host, Keys.Up);
        Assert.Equal("LITTLEROOT_TOWN_BRENDANS_HOUSE_1F", host.Snapshot.MapName);
        Assert.Equal(8, Pos(host).X);
    }

    [Fact]
    public void MaysHouseIsBrendansMirrored()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        var play = new RomPlay(host);
        play.Warp(14, 8, Keys.Up, "LITTLEROOT_TOWN_MAYS_HOUSE_1F");
        // May's door leads to her house's warp 1, the mat at (2, 8): left where Brendan's is right
        Assert.Equal((2, 8), Pos(host));
        Assert.Equal((11, 9), host.Grid!.MapBounds);
        Assert.Equal(host.Data.Mb["MB_SOUTH_ARROW_WARP"], host.Grid.BehaviorAtMap(1, 8));
        Assert.Equal(host.Data.Mb["MB_SOUTH_ARROW_WARP"], host.Grid.BehaviorAtMap(2, 8));
        // the stairs at the top left, mirroring Brendan's
        play.WalkTo(2, 3);
        TakeWarp(host, Keys.Up);
        Assert.Equal("LITTLEROOT_TOWN_MAYS_HOUSE_2F", host.Snapshot.MapName);
        Assert.Equal((9, 8), host.Grid!.MapBounds);
        Assert.Equal((1, 2), Pos(host));
    }

    // -- the start menu and saving -----------------------------------------------------------

    [Fact]
    public void StartMenuIsReadAndChosenFrom()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        OpenStartMenu(host);
        var s = host.Snapshot;
        Assert.Equal((Mode.Menu, "start_menu"), (s.Mode, s.Screen));
        Assert.Equal("start", s.Menu!.Kind);
        // no Pokémon or Pokédex yet
        Assert.Equal(new[] { "BAG", PlayerName(host), "SAVE", "OPTION", "EXIT" }, s.Menu.Items);
        Assert.Equal((0, 0, 4), (s.Menu.Cursor, s.Menu.Min, s.Menu.Max));
        host.Step(Keys.Up);                                             // wraps around to EXIT
        host.Step(0);
        Assert.Equal(4, host.Snapshot.Menu!.Cursor);
        host.Step(Keys.B);                                              // B closes it
        for (int i = 0; i < 10; i++) host.Step(0);
        Assert.Equal(Mode.Overworld, host.Snapshot.Mode);
        Assert.Null(host.Snapshot.Menu);

        OpenStartMenu(host);
        Assert.Equal(4, host.Snapshot.Menu!.Cursor);                    // the game remembers the cursor
        var it = host.RunIntent(Intent.Choose(4));                      // EXIT
        Assert.Equal(IntentStatus.Done, it.Status);
        for (int i = 0; i < 10; i++) host.Step(0);
        Assert.Equal(Mode.Overworld, host.Snapshot.Mode);
    }

    [Fact]
    public void StartMenuListsWhatThePlayerHas()
    {
        using var host = Open(State.RunningShoes);
        if (host == null) return;
        OpenStartMenu(host);
        Assert.Equal(new[] { "POKéDEX", "POKéMON", "BAG", PlayerName(host), "SAVE", "OPTION", "EXIT" },
                     host.Snapshot.Menu!.Items);
    }

    [Fact]
    public void OpeningTheStartMenuNeverShowsTheScreen()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        var modes = new List<Mode> { host.Step(Keys.Start).Snapshot.Mode };
        for (int i = 0; i < 20; i++) modes.Add(host.Step(0).Snapshot.Mode);
        Assert.DoesNotContain(Mode.Screen, modes);
        int menuAt = modes.IndexOf(Mode.Menu);
        Assert.True(menuAt > 0);
        Assert.All(modes.Take(menuAt), m => Assert.Equal(Mode.Transition, m));
        Assert.All(modes.Skip(menuAt), m => Assert.Equal(Mode.Menu, m));
    }

    [Fact]
    public void ExitClosesTheStartMenuWithoutShowingTheScreen()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        OpenStartMenu(host);
        host.Step(Keys.Up);                                             // EXIT
        host.Step(0);
        var seen = new List<Snapshot> { host.Step(Keys.A).Snapshot };
        for (int i = 0; i < 5; i++) seen.Add(host.Step(0).Snapshot);
        Assert.DoesNotContain(Mode.Screen, seen.Select(s => s.Mode));
        Assert.Equal((Mode.Transition, "start"), (seen[0].Mode, seen[0].Menu?.Kind));
        Assert.All(seen.Skip(1), s => Assert.Equal(Mode.Overworld, s.Mode));
    }

    [Fact]
    public void ComingBackFromTheBagReopensTheStartMenuWithoutFlicker()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        OpenStartMenu(host);
        host.Step(Keys.A);                                              // BAG, the first item here
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Screen == "CB2_BagMenuRun", 120));
        Assert.Equal(Mode.Screen, host.Snapshot.Mode);
        for (int i = 0; i < 30; i++) host.Step(0);

        var seen = new List<Snapshot> { host.Step(Keys.B).Snapshot };
        for (int i = 0; i < 80; i++) seen.Add(host.Step(0).Snapshot);
        var modes = seen.Select(s => s.Mode).ToList();
        Assert.DoesNotContain(Mode.Screen, modes.Skip(1).SkipWhile(m => m == Mode.Screen));
        Assert.DoesNotContain(Mode.Overworld, modes);
        int menuAt = modes.IndexOf(Mode.Menu);
        Assert.True(menuAt > 0);
        Assert.All(modes.Skip(menuAt), m => Assert.Equal(Mode.Menu, m));
        Assert.All(seen.Where(s => s.Mode != Mode.Screen && s.Fade.Amount < 1), s => Assert.Equal("start", s.Menu?.Kind));
        Assert.Equal(0, host.Snapshot.Menu!.Cursor);                    // still on BAG
    }

    [Fact]
    public void NotSavingGoesBackToTheStartMenu()
    {
        using var host = Open(State.Littleroot);
        if (host == null) return;
        OpenStartMenu(host);
        host.RunIntent(Intent.Choose(2));                               // SAVE
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Menu is { Kind: "yesno" }, 200));
        var s = host.Snapshot;
        Assert.Equal((Mode.Script, "save"), (s.Mode, s.Screen));
        Assert.Equal("Would you like to save the game?", s.Text!.Full);
        Assert.Equal(new[] { "YES", "NO" }, s.Menu!.Items);
        Assert.Equal("LITTLEROOT TOWN", s.SaveInfo!.Location);
        Assert.Equal(new[] { "PLAYER", "BADGES", "TIME" }, s.SaveInfo.Rows.Select(r => r.Label));   // no Pokédex yet
        Assert.Equal(PlayerName(host), s.SaveInfo.Rows[0].Value);
        Assert.Equal("0", s.SaveInfo.Rows[1].Value);
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.Choose(1)).Status);   // NO
        host.Step(0);
        Assert.Equal((Mode.Menu, "start"), (host.Snapshot.Mode, host.Snapshot.Menu!.Kind));
        Assert.Null(host.Snapshot.SaveInfo);
        Assert.Null(host.Snapshot.Text);
    }

    [Fact]
    public void SavingIsADialogueOverTheField()
    {
        using var host = Open(State.RunningShoes);
        if (host == null) return;
        OpenStartMenu(host);
        var seen = new List<Snapshot>();
        host.Submit(Intent.Choose(4));                                  // SAVE
        for (int i = 0; i < 200 && host.Snapshot.Menu is not { Kind: "yesno" }; i++) seen.Add(host.Step().Snapshot);
        var s = host.Snapshot;
        Assert.Equal((Mode.Script, "save"), (s.Mode, s.Screen));
        Assert.Equal("LITTLEROOT TOWN", s.SaveInfo!.Location);
        Assert.Equal(new[] { "PLAYER", "BADGES", "POKéDEX", "TIME" }, s.SaveInfo.Rows.Select(r => r.Label));
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.Choose(0)).Status);   // YES
        for (int i = 0; i < 600 && host.Snapshot.Mode != Mode.Overworld; i++)
        {
            seen.Add(host.Step().Snapshot);
            // a first save asks nothing more; answer YES if the game asks to overwrite
            if (host.Snapshot.Menu is { Kind: "yesno" }) host.RunIntent(Intent.Choose(0));
            else if (host.Snapshot.Text is { Waiting: true }) host.RunIntent(Intent.AdvanceText());
        }
        Assert.Equal(Mode.Overworld, host.Snapshot.Mode);
        Assert.DoesNotContain(seen, x => x.Mode == Mode.Screen);
        Assert.Contains(seen, x => x.Text?.Full == $"{PlayerName(host)} saved the game.");
    }

    // -- encounters and battles --------------------------------------------------------------

    [Fact]
    public void EncounterSwitchesToScreenModeAndBack()
    {
        using var host = Open(State.RunningShoes);
        if (host == null) return;
        var play = new RomPlay(host);
        play.Cross(Keys.Up, "ROUTE101");
        var (a, b) = play.GrassPair();
        play.WalkTo(a.x, a.y);
        // back and forth in the grass until something jumps out
        for (int i = 0; i < 400 && host.Snapshot.Mode == Mode.Overworld; i++)
        {
            var target = Pos(host) == a ? b : a;
            uint key = target.x > Pos(host).X ? Keys.Right : target.x < Pos(host).X ? Keys.Left
                     : target.y > Pos(host).Y ? Keys.Down : Keys.Up;
            for (int f = 0; f < 20 && host.Snapshot.Mode == Mode.Overworld; f++) host.Step(key);
        }
        Assert.Equal(Mode.Transition, host.Snapshot.Mode);
        var start = host.RunUntil(r => r.Events.Any(e => e.Kind == "battle_started"), 300);
        Assert.NotNull(start);
        Assert.Equal(Mode.Screen, start!.Snapshot.Mode);
        Assert.NotNull(start.Snapshot.Battle);
        play.Settle();                                                  // fight it out
        Assert.Equal((Mode.Overworld, "ROUTE101"), (host.Snapshot.Mode, host.Snapshot.MapName));
    }

    [Fact]
    public void BattleTransitionKeepsTheFieldThroughItsIntro()
    {
        using var host = Open(State.RunningShoes);
        if (host == null) return;
        var play = new RomPlay(host);
        play.Cross(Keys.Up, "ROUTE101");
        var (a, b) = play.GrassPair();
        play.WalkTo(a.x, a.y);
        // walk in the grass until the wild battle's transition starts
        for (int i = 0; i < 400 && host.Snapshot.Screen != "CB2_OverworldBasic"; i++)
        {
            var target = Pos(host) == a ? b : a;
            uint key = target.x > Pos(host).X ? Keys.Right : target.x < Pos(host).X ? Keys.Left
                     : target.y > Pos(host).Y ? Keys.Down : Keys.Up;
            for (int f = 0; f < 20 && host.Snapshot.Screen != "CB2_OverworldBasic"; f++)
                host.Step(host.Snapshot.Mode == Mode.Overworld ? key : 0);
        }
        Assert.Equal("CB2_OverworldBasic", host.Snapshot.Screen);
        // up to the battle screen: the field stays (TRANSITION, map loaded) the whole time the
        // game still draws it, through the intro's flashes and the main effect
        var frames = new List<Snapshot> { host.Snapshot };
        while (frames.Count < 400 && host.Snapshot.Mode != Mode.Screen) frames.Add(host.Step(0).Snapshot);
        Assert.Equal(Mode.Screen, host.Snapshot.Mode);
        var field = frames.Take(frames.Count - 1).ToList();
        Assert.All(field, s => Assert.Equal((Mode.Transition, true), (s.Mode, s.MapLoaded)));
        Assert.All(field, s => Assert.NotNull(s.Player));
        Assert.Contains(field, s => s.Fade.Amount > 0);                  // the intro's flashes
        // the wild battle against a weaker Pokémon here is the slice transition: the game's
        // screen reworks the field, which the snapshot describes
        var slice = field.Where(s => s.FieldComposite != null).ToList();
        Assert.InRange(slice.Count, 10, 60);
        // the field slides away line by line: line 2 (an odd line's, scrolled left) shows the
        // field from further right every frame, all the way off the screen, and less of the
        // field shows each frame; the battle screen follows straight on
        static int Shown(FieldComposite c) => Enumerable.Range(0, c.Width * c.Height).Count(i => c.Field[i * 4 + 3] != 0);
        var offsets = slice.Select(s => (int)s.FieldComposite!.Field[2 * 240 * 4]).ToList();
        Assert.Equal(offsets.OrderBy(x => x), offsets);
        Assert.Equal(0, offsets[0]);
        Assert.True(offsets[^1] >= 232, $"{offsets[^1]}");
        var shown = slice.Select(s => Shown(s.FieldComposite!)).ToList();
        Assert.Equal(240 * 160, shown[0]);
        Assert.Equal(shown.OrderByDescending(x => x), shown);
        Assert.True(shown[^1] < 240 * 160 / 20, $"{shown[^1]}");
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Battle != null, 300));
    }

    // -- ledges ------------------------------------------------------------------------------

    [Fact]
    public void LedgeJumpMovesLikeTheGameAndOnlyOneWay()
    {
        using var host = Open(State.RunningShoes);
        if (host == null) return;
        var play = new RomPlay(host);
        play.Cross(Keys.Up, "ROUTE101");
        play.WalkTo(8, 5);                                              // above the upper ledge at (8, 6)
        play.Face(Keys.Down);
        // the coordinates move onto the ledge when the jump starts and on to the landing tile
        // halfway through, and the object's movement action says it is a jump the whole time
        var seen = new List<(int X, int Y, bool Jumping)> { (8, 5, false) };
        for (int i = 0; i < 50; i++)
        {
            var p = host.Step(i < 4 ? Keys.Down : 0).Snapshot.Objects.Single(o => o.IsPlayer);
            if (seen[^1] != (p.X, p.Y, p.Jumping)) seen.Add((p.X, p.Y, p.Jumping));
        }
        Assert.Equal(new[] { (8, 5, false), (8, 6, true), (8, 7, true), (8, 7, false) }, seen);
        // and not back up
        for (int i = 0; i < 40; i++) host.Step(Keys.Up);
        for (int i = 0; i < 20; i++) host.Step(0);
        Assert.Equal((8, 7), Pos(host));
    }

    // -- Oldale ------------------------------------------------------------------------------

    [Fact]
    public void MapFeaturesFindOldalesBuildings()
    {
        using var host = Open(State.RunningShoes);
        if (host == null) return;
        var play = new RomPlay(host);
        play.Cross(Keys.Up, "ROUTE101");
        play.Cross(Keys.Up, "OLDALE_TOWN");
        var f = MapFeatures.Find(host.Grid!, margin: 6);
        // each where its door is (the decomp's warps)
        AssertBuildingWithDoor(f, FeatureKind.PokemonCenter, 6, 16);
        AssertBuildingWithDoor(f, FeatureKind.Mart, 14, 6);
        Assert.Contains(f, x => x.Kind == FeatureKind.OldaleHouse);
    }

    [Fact]
    public void PokemonCenterHasItsOwnRoom()
    {
        using var host = Open(State.RunningShoes);
        if (host == null) return;
        var play = new RomPlay(host);
        play.Cross(Keys.Up, "ROUTE101");
        play.Cross(Keys.Up, "OLDALE_TOWN");
        play.Warp(6, 16, Keys.Up, "OLDALE_TOWN_POKEMON_CENTER_1F");
        Assert.Equal((14, 9), host.Grid!.MapBounds);
        Assert.Equal((7, 8), Pos(host));                                // warp 0, the right of the mat
        Assert.Contains(host.Snapshot.Objects, o => o.Gfx == "NURSE" && (o.X, o.Y) == (7, 2));
        Assert.Equal(host.Data.Mb["MB_SOUTH_ARROW_WARP"], host.Grid.BehaviorAtMap(6, 8));
        Assert.Equal(1, host.Grid.CollisionAt(7, 3));                   // the counter
    }

    [Fact]
    public void MartHasItsOwnRoom()
    {
        using var host = Open(State.RunningShoes);
        if (host == null) return;
        var play = new RomPlay(host);
        play.Cross(Keys.Up, "ROUTE101");
        play.Cross(Keys.Up, "OLDALE_TOWN");
        play.Warp(14, 6, Keys.Up, "OLDALE_TOWN_MART");
        Assert.Equal((11, 8), host.Grid!.MapBounds);
        Assert.Equal((3, 7), Pos(host));                                // warp 0
        Assert.Contains(host.Snapshot.Objects, o => o.Gfx == "MART_EMPLOYEE");
    }
}
