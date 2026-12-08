// The static map reader, renderer and site generator, on the synthetic ROM (and a real ROM
// when EMERALD_ROM is set).
using System;
using System.IO;
using System.Linq;
using Emerald.Bridge;
using MapViewer;
using Xunit;

namespace Emerald.Bridge.Tests;

public class MapViewerTests
{
    static RomMaps Fake() => new(FakeRom.Build());

    [Fact]
    public void ListsAndReadsMaps()
    {
        var maps = Fake();
        Assert.Equal(new[] { "PETALBURG_CITY", "SLATEPORT_CITY" }, maps.List().Select(m => m.name));
        var m = maps.Read(0, 0)!;
        Assert.Equal((24, 16), (m.Width, m.Height));
        Assert.Equal(2, m.Metatile(0, 0));
        Assert.Equal(1, m.Collision(0, 0));
        Assert.Equal(4, m.Elevation(11, 4));
        Assert.Equal(maps.Data.Mb["MB_TALL_GRASS"], m.Behavior(3, 3));
        Assert.Null(maps.Read(1, 0));
    }

    [Fact]
    public void ClassifiesWalkability()
    {
        var maps = Fake();
        var m = maps.Read(0, 0)!;
        var d = maps.Data;
        Assert.Equal(WalkClass.Blocked, m.Classify(0, 0, d));
        Assert.Equal(WalkClass.Walkable, m.Classify(1, 1, d));
        Assert.Equal(WalkClass.Surfable, m.Classify(16, 5, d));
        Assert.Equal(WalkClass.Ledge, m.Classify(11, 9, d));
    }

    [Fact]
    public void RejectsOtherGames()
    {
        var rom = FakeRom.Build();
        rom[EmeraldData.Load().Sym["RomHeaderGameCode"] - RomImage.Base] = (byte)'X';
        Assert.Throws<InvalidOperationException>(() => new RomMaps(rom));
    }

    [Fact]
    public void RendersMetatileGraphics()
    {
        var maps = Fake();
        var (w, h, rgba) = new MapRenderer(maps.Rom).Render(maps.Read(0, 0)!);
        Assert.Equal((24 * 16, 16 * 16), (w, h));
        int At(int tx, int ty) { int o = (ty * 16 * w + tx * 16 + 8) * 4; return rgba[o] | rgba[o + 1] << 8 | rgba[o + 2] << 16; }
        Assert.NotEqual(At(1, 1), At(16, 5));   // grass vs water
        Assert.Equal(At(1, 1), At(2, 10));      // same metatile, same pixels
    }

    [Fact]
    public void PngHasValidStructure()
    {
        var png = MapRenderer.Png(2, 2, new byte[16]);
        Assert.Equal(new byte[] { 0x89, 0x50, 0x4E, 0x47 }, png[..4]);
        Assert.Equal("IEND", System.Text.Encoding.ASCII.GetString(png[^8..^4]));
    }

    [Fact]
    public void WritesAStaticSite()
    {
        var dir = Path.Combine(Path.GetTempPath(), "mapviewer-" + Guid.NewGuid());
        try
        {
            Assert.Equal(1, SiteWriter.Write(Fake(), dir, new[] { "SLATEPORT_CITY" }));
            foreach (var f in new[] { "index.html", "maps.js", "viewer.js", "viewer.css", "maps/0_1.html", "maps/0_1.png" })
                Assert.True(File.Exists(Path.Combine(dir, f)), f);
            Assert.False(File.Exists(Path.Combine(dir, "maps/0_0.html")));
            Assert.Contains("\"name\":\"SLATEPORT_CITY\"", File.ReadAllText(Path.Combine(dir, "maps/0_1.html")));
            Assert.Throws<ArgumentException>(() => SiteWriter.Write(Fake(), dir, new[] { "NOWHERE" }));
        }
        finally { if (Directory.Exists(dir)) Directory.Delete(dir, true); }
    }

    [Fact]
    public void RealRomMapsAllRead()
    {
        var path = Environment.GetEnvironmentVariable("EMERALD_ROM");
        if (path == null) return;
        var maps = new RomMaps(File.ReadAllBytes(path));
        var renderer = new MapRenderer(maps.Rom);
        var list = maps.List().ToList();
        Assert.Contains(list, m => m.name == "LITTLEROOT_TOWN");
        foreach (var (g, n, name) in list)
        {
            var m = maps.Read(g, n);
            Assert.True(m != null, name);
            Assert.Equal(m!.Width * 16, renderer.Render(m).width);
        }
    }
}
