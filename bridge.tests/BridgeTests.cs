// Port of tests/test_emerald.py: the bridge against FakeEmerald (no ROM needed).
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
        var npc = s.ObjectByLocalId(3)!;
        Assert.Equal((8, 1, 7), (npc.X, npc.Y, npc.GfxId));
        Assert.Equal((10, 8), host.Grid!.MapBounds);
    }

    [Fact]
    public void LedgesAreOneWay()
    {
        var (_, host) = Make(start: (1, 7));
        var g = host.Grid!;
        var down = g.FindPath((1, 0), 3, (1, 7))!;
        Assert.Contains(down, s => s.Jump);
        var up = g.FindPath((1, 7), 3, (1, 0))!;
        Assert.All(up.Where(s => s.Y == 4), s => Assert.True(s.X >= 6));
    }

    [Fact]
    public void WaterNeedsSurfAndApproximateTargetSnaps()
    {
        var (_, host) = Make();
        var g = host.Grid!;
        Assert.Null(g.FindPath((0, 0), 3, (4, 6)));
        Assert.Equal((3, 2), g.NearestReachable((0, 0), 3, (3, 2)));
        Assert.Contains(g.NearestReachable((0, 0), 3, (4, 6))!.Value, new[] { (4, 5), (4, 7), (3, 6) });
    }

    [Fact]
    public void GotoWalksAndRuns()
    {
        var (fake, host) = Make();
        var it = host.RunIntent(Intent.GoTo(9, 7));
        Assert.Equal(IntentStatus.Done, it.Status);
        Assert.Equal((9, 7), fake.PlayerPos);
        uint runFrames = fake.Frame;
        var (fake2, host2) = Make();
        Assert.Equal(IntentStatus.Done, host2.RunIntent(Intent.GoTo(9, 7, run: false)).Status);
        Assert.True(fake2.Frame > runFrames * 1.5);
    }

    [Fact]
    public void GotoApproximateLocation()
    {
        var (fake, host) = Make();
        var it = host.RunIntent(Intent.GoTo(4, 6));
        Assert.Equal(IntentStatus.Done, it.Status);
        Assert.Equal(it.SnappedTo, fake.PlayerPos);
        (fake, host) = Make();
        it = host.RunIntent(Intent.GoTo(4, 6, exact: true));
        Assert.Equal((IntentStatus.Aborted, "unreachable"), (it.Status, it.Reason));
    }

    [Fact]
    public void GotoReplansAroundNpcThatStepsIn()
    {
        var (fake, host) = Make(npcs: new[] { new FakeNpc(5, 9, 0) });
        var it = host.Submit(Intent.GoTo(9, 3));
        for (int i = 0; i < 20; i++) host.Step();
        fake.MoveNpc(5, 9, 2);
        for (int i = 0; i < 2000 && !it.Finished; i++) host.Step();
        Assert.Equal(IntentStatus.Done, it.Status);
        Assert.Equal((9, 3), fake.PlayerPos);
    }

    [Fact]
    public void TriggerAbortsGotoWithScriptReason()
    {
        var (_, host) = Make(trigger: (5, 0, "Trainer spotted you!"));
        var it = host.RunIntent(Intent.GoTo(9, 0));
        Assert.Equal((IntentStatus.Aborted, "script"), (it.Status, it.Reason));
        Assert.Equal("Trainer spotted you!", host.Snapshot.Text!.Full);
    }

    [Fact]
    public void EncounterAbortsThenResumes()
    {
        var rows = Rows.ToArray();
        rows[0] = "...E......";
        var (_, host) = Make(rows);
        var it = host.RunIntent(Intent.GoTo(9, 0));
        Assert.Equal(IntentStatus.Aborted, it.Status);
        Assert.StartsWith("screen:BattleMainCB2", it.Reason);
        Assert.NotNull(host.RunUntil(r => r.Snapshot.Mode == Mode.Overworld, 200));
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.GoTo(9, 0)).Status);
    }

    [Fact]
    public void InteractDialogueAndYesNo()
    {
        var (fake, host) = Make(npcs: new[] { new FakeNpc(1, 8, 1, Text: "Want a potion?", YesNo: true) });
        var it = host.RunIntent(Intent.Interact(1));
        Assert.Equal(IntentStatus.Done, it.Status);
        Assert.Equal(new[] { 1 }, fake.Talked);
        Assert.Equal(Mode.Script, host.Snapshot.Mode);
        Assert.Equal("Want a potion?", host.Snapshot.Text!.Full);
        Assert.Equal("menu", host.RunIntent(Intent.AdvanceText(untilClosed: true)).Reason);
        Assert.Equal("yesno", host.Snapshot.Menu!.Kind);
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.Choose(1)).Status);
        Assert.Equal(1, fake.MenuResult);
        Assert.Equal(Mode.Overworld, host.Snapshot.Mode);
    }

    [Fact]
    public void ChooseCancelPressesB()
    {
        var (fake, host) = Make(npcs: new[] { new FakeNpc(1, 1, 0, Text: "Sure?", YesNo: true) });
        host.RunIntent(Intent.Interact(1));
        host.RunIntent(Intent.AdvanceText(untilClosed: true));
        var it = host.RunIntent(Intent.Choose(-1));
        Assert.Equal(IntentStatus.Done, it.Status);
        Assert.Equal(1, fake.MenuResult);
    }

    [Fact]
    public void InteractAcrossWaterAndMissingNpc()
    {
        var (fake, host) = Make(npcs: new[] { new FakeNpc(2, 4, 6) });
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.Interact(2)).Status);
        Assert.Equal(new[] { 2 }, fake.Talked);
        (_, host) = Make(npcs: new[] { new FakeNpc(2, 0, 0) }, start: (9, 7));
        var it = host.RunIntent(Intent.Interact(99));
        Assert.Equal((IntentStatus.Aborted, "no_such_object"), (it.Status, it.Reason));
    }

    [Fact]
    public void FaceAndIntentsRejectedInWrongMode()
    {
        var (fake, host) = Make(npcs: new[] { new FakeNpc(1, 1, 0, Text: "Hi") });
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.Face(Dir.East)).Status);
        Assert.Equal(Dir.East, host.Snapshot.Player!.Facing);
        Assert.Equal((0, 0), fake.PlayerPos);
        var it = host.RunIntent(Intent.AdvanceText());
        Assert.Equal((IntentStatus.Aborted, "overworld"), (it.Status, it.Reason));
        host.RunIntent(Intent.Interact(1));
        it = host.RunIntent(Intent.GoTo(5, 5));
        Assert.Equal((IntentStatus.Aborted, "script"), (it.Status, it.Reason));
    }

    [Fact]
    public void MapConnectionTranslatesGoal()
    {
        var north = new FakeMapSpec { Rows = Enumerable.Repeat("..........", 9).ToArray(), Num = 16 };
        var (fake, host) = Make(start: (2, 1), north: north);
        var it = host.RunIntent(Intent.GoTo(2, -3));
        Assert.Equal(IntentStatus.Done, it.Status);
        Assert.Equal("ROUTE101", host.Snapshot.MapName);
        Assert.Equal((2, 6), fake.PlayerPos);
    }

    [Fact]
    public void EventsAndReplacement()
    {
        var (_, host) = Make(npcs: new[] { new FakeNpc(1, 8, 1, Text: "Yo") });
        var first = host.Submit(Intent.GoTo(9, 7));
        host.Step();
        host.Submit(Intent.GoTo(0, 3));
        host.Step();
        Assert.Equal((IntentStatus.Aborted, "replaced"), (first.Status, first.Reason));
        var kinds = new System.Collections.Generic.List<string>();
        host.Submit(Intent.Interact(1));
        for (int i = 0; i < 600 && host.Snapshot.Mode != Mode.Script; i++)
            kinds.AddRange(host.Step().Events.Select(e => e.Kind));
        Assert.Contains("player_step", kinds);
        Assert.Contains("text_opened", kinds);
        Assert.Contains("mode_changed", kinds);
    }

    [Fact]
    public void RawInputCancelsWalk()
    {
        var (_, host) = Make();
        var it = host.Submit(Intent.GoTo(9, 7));
        host.Step();
        host.Step(Keys.Start);
        Assert.Equal((IntentStatus.Aborted, "user_input"), (it.Status, it.Reason));
        host.RawKeys = 0;
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.Press(Keys.Start, 2)).Status);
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
        Assert.Equal(IntentStatus.Done, host.RunIntent(Intent.GoTo(5, -4)).Status);
        Assert.Equal("ROUTE101", host.Snapshot.MapName);
    }
}
