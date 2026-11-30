// Checks against a real Pokémon Emerald (US) ROM. They pass trivially unless EMERALD_ROM is set:
//
//   EMERALD_ROM=path/to/emerald.gba EMERALD_STATE=path/to/overworld.ss1 dotnet test bridge.tests
//
// EMERALD_STATE is a savestate in the overworld with the player in control (F5 in the
// Godot client). Without it only the boot check runs.
using System;
using System.IO;
using System.Linq;
using Emerald.Bridge;
using Xunit;

namespace Emerald.Bridge.Tests;

public class RomTests
{
    static readonly string? Rom = Environment.GetEnvironmentVariable("EMERALD_ROM");
    static readonly string? State = Environment.GetEnvironmentVariable("EMERALD_STATE");

    static EmeraldHost? Overworld()
    {
        if (Rom == null || State == null) return null;
        var host = EmeraldHost.Open(Rom);
        host.LoadState(File.ReadAllBytes(State));
        host.Step();
        Assert.Equal(Mode.Overworld, host.Snapshot.Mode);
        return host;
    }

    [Fact]
    public void BootReachesTitleScreen()
    {
        if (Rom == null) return;
        using var host = EmeraldHost.Open(Rom);
        var seen = new System.Collections.Generic.HashSet<string>();
        for (int i = 0; i < 60 * 30; i++) seen.Add(host.Step().Snapshot.Screen);
        Assert.Equal(Mode.Screen, host.Snapshot.Mode);
        Assert.True(seen.Contains("CB2_InitTitleScreen") || seen.Any(s => s.Contains("Title") || s == "MainCB2"),
                    string.Join(", ", seen));
    }

    [Fact]
    public void OverworldSnapshotIsConsistent()
    {
        using var host = Overworld();
        if (host == null) return;
        var s = host.Snapshot;
        var p = s.Player!;
        Assert.NotEqual($"MAP_{s.MapGroup}_{s.MapNum}", s.MapName);
        uint sb1 = host.Core.U32(host.Data.Sym["gSaveBlock1Ptr"]);
        Assert.Equal((p.X, p.Y), ((int)host.Core.S16(sb1), (int)host.Core.S16(sb1 + 2)));
        var g = host.Grid!;
        var (w, h) = g.MapBounds;
        Assert.InRange(p.X, 0, w - 1);
        Assert.InRange(p.Y, 0, h - 1);
        Assert.Equal(0, g.CollisionAt(p.X, p.Y));
    }

    [Fact]
    public void RawInputMovesThePlayer()
    {
        using var host = Overworld();
        if (host == null) return;
        var start = host.Snapshot.Player!;
        bool moved = false;
        foreach (var key in new[] { Keys.Down, Keys.Up, Keys.Left, Keys.Right })
        {
            for (int i = 0; i < 24; i++) host.Step(key);
            for (int i = 0; i < 20; i++) host.Step(0);
            if (host.Snapshot.Mode != Mode.Overworld) return;   // a script or encounter took over: fine
            var p = host.Snapshot.Player!;
            moved |= (p.X, p.Y) != (start.X, start.Y);
            uint sb1 = host.Core.U32(host.Data.Sym["gSaveBlock1Ptr"]);
            Assert.Equal((p.X, p.Y), ((int)host.Core.S16(sb1), (int)host.Core.S16(sb1 + 2)));
        }
        Assert.True(moved, "the player never moved in any direction");
    }
}
