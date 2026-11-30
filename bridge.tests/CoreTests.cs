// The real core (host/libgbahost.so) on the homebrew test ROM; skipped if not built.
using System.IO;
using Emerald.Bridge;
using Xunit;

namespace Emerald.Bridge.Tests;

public class CoreTests
{
    static string Root
    {
        get
        {
            var d = new DirectoryInfo(System.AppContext.BaseDirectory);
            while (d != null && !File.Exists(Path.Combine(d.FullName, "testrom", "shadowtest.gba"))) d = d.Parent;
            return d?.FullName ?? "";
        }
    }

    static bool Available => File.Exists(Path.Combine(Root, "host", "libgbahost.so"));

    [Fact]
    public void StepsReadsAndSavestates()
    {
        if (!Available) return;   // build with `make -C host`
        var rom = Path.Combine(Root, "testrom", "shadowtest.gba");
        using var core = new GbaCore(rom);
        for (int i = 0; i < 30; i++) core.RunFrame();
        Assert.Equal(File.ReadAllBytes(rom)[0xA0..0xA4], core.Read(0x080000A0, 4));
        var state = core.SaveState()!;
        uint frame = core.Frame;
        var video = core.VideoRgba()!;
        for (int i = 0; i < 200; i++) core.RunFrame();
        core.LoadState(state);
        Assert.Equal(frame, core.Frame);
        Assert.Equal(240 * 160 * 4, video.Length);
        Assert.Equal(255, video[3]);
    }

    [Fact]
    public void RejectsNonEmeraldRom()
    {
        if (!Available) return;
        var ex = Assert.Throws<System.InvalidOperationException>(() =>
            new EmeraldHost(new GbaCore(Path.Combine(Root, "testrom", "shadowtest.gba"))));
        Assert.Contains("Emerald", ex.Message);
    }
}
