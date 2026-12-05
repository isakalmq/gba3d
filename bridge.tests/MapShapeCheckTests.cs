// MapShapeCheck: the checks tools/mapcheck runs on every map, here on FakeEmerald maps.
using System.Linq;
using Emerald.Bridge;
using Xunit;

namespace Emerald.Bridge.Tests;

public class MapShapeCheckTests
{
    static MapGrid Grid(params string[] rows) =>
        new EmeraldHost(new FakeEmerald(new FakeMapSpec { Rows = rows }, (0, 0))).Grid!;

    static readonly string[] Clifftop =
    {
        "..........",
        "..(^^)....",
        "..[..]....",
        "..{ck}....",
        "..........",
    };

    [Fact]
    public void ASolvedClifftopPasses()
    {
        var g = Grid(Clifftop);
        Assert.Empty(MapShapeCheck.Run(g, MapShape.Solve(g, TileShapes.For(g.Data))));
    }

    [Fact]
    public void AFlatClifftopFailsItsFacesAndStairs()
    {
        // what the old Route 111 bug looked like: the cliff drawn, the heights flat
        var g = Grid(Clifftop);
        var fails = MapShapeCheck.Run(g, MapShape.Flat(g, TileShapes.For(g.Data)));
        Assert.Contains(new ShapeFailure(ShapeRule.Stairs, 4, 3, "flat: 0 to 0"), fails);
        Assert.Contains(fails, f => f.Rule == ShapeRule.Face && (f.X, f.Y) == (3, 3));   // the face over the ground below
        Assert.DoesNotContain(fails, f => f.Rule is ShapeRule.Step or ShapeRule.Ledge);
    }

    [Fact]
    public void TheDemoMapPasses()
    {
        var host = new EmeraldHost(FakeEmerald.Demo());
        var fails = MapShapeCheck.Run(host.Grid!, MapShape.Solve(host.Grid!, TileShapes.For(host.Grid!.Data)));
        Assert.Empty(fails);
    }

    [Fact]
    public void LedgesAreJumpedDownhillOrLevel()
    {
        var g = Grid("....", "vvvv", "....");
        Assert.Empty(MapShapeCheck.Run(g, MapShape.Flat(g)));
    }
}
