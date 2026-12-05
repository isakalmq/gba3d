// MapShape: heights worked out from the cliffs a map draws (TileShapes), not from the tiles'
// elevation. Maps use the General tileset's real cliff metatiles (FakeEmerald's legend).
using System.Linq;
using Emerald.Bridge;
using Xunit;

namespace Emerald.Bridge.Tests;

public class MapShapeTests
{
    static MapGrid Grid(params string[] rows) =>
        new EmeraldHost(new FakeEmerald(new FakeMapSpec { Rows = rows }, (0, 0))).Grid!;

    static MapShape Solve(MapGrid g) => MapShape.Solve(g, TileShapes.For(g.Data));

    [Fact]
    public void ShapeTableKnowsTheGeneralTilesetsCliffs()
    {
        var g = Grid("....");
        var shapes = TileShapes.For(g.Data);
        Assert.Equal(new TileShape(ShapeKind.Face, Dirs.N), shapes.Get(g, 0x079));     // a south-facing face
        Assert.Equal(new TileShape(ShapeKind.Face, Dirs.E), shapes.Get(g, 0x070));     // a west side: up to the east
        Assert.Equal(new TileShape(ShapeKind.Rim, Dirs.S | Dirs.E), shapes.Get(g, 0x068));
        Assert.Equal(new TileShape(ShapeKind.Stairs, Dirs.N), shapes.Get(g, 0x0AF));
        Assert.Equal(TileShape.Ground, shapes.Get(g, 0x001));                          // grass
        Assert.Equal(TileShape.Ground, shapes.Get(g, 0x210));   // the fake's secondary tileset has no labels
        Assert.Equal(TileShape.Ground, TileShapes.Empty.Get(g, 0x079));
    }

    [Fact]
    public void AClifftopStandsAsHighAsItsFaceIsDeep()
    {
        var g = Grid(
            "..........",
            "..(^^)....",
            "..[..]....",
            "..{ck}....",
            "..........");
        var m = Solve(g);
        Assert.Equal(0, m.Conflicts);
        Assert.Equal(0, m.Level(0, 0));
        Assert.Equal(1, m.Level(3, 2));          // the top
        Assert.Equal(1, m.Level(1 + 2, 1));      // its rim
        Assert.Equal(1, m.Level(3, 3));          // the face rows are the top's front edge
        Assert.Equal(0, m.Level(3, 4));          // the ground below
        Assert.Equal((0, 1), (m.BottomLevel(4, 3), m.Level(4, 3)));   // the stairs climb it
        Assert.Equal(0.5f, m.CentreLevel(4, 3));
        Assert.Equal(ShapeKind.Stairs, m.ShapeAt(4, 3).Kind);
        // the game's elevation says nothing about it: top and bottom are both elevation 3
        Assert.Equal(g.ElevationAt(0, 0), g.ElevationAt(3, 2));
    }

    [Fact]
    public void ATwoRowFaceIsTwoLevels()
    {
        var m = Solve(Grid(
            "..(^^^)...",
            "..[...]...",
            "..{ccc}...",
            "..{ccc}...",
            ".........."));
        Assert.Equal(0, m.Conflicts);
        Assert.Equal(2, m.Level(4, 1));
        Assert.Equal(0, m.Level(4, 4));
    }

    [Fact]
    public void TheSeaIsLevelZeroAndTheShoreMeetsIt()
    {
        var sea = Enumerable.Repeat("~~~~~~~~~~", 7);
        var m = Solve(Grid(sea.Concat(new[]
        {
            "..........",
            "..(^^)....",
            "..[..]....",
            "..{cc}....",
            "..........",
        }).ToArray()));
        Assert.Equal(0, m.Level(0, 0));          // the sea
        Assert.Equal(0, m.Level(0, 7));          // the shore
        Assert.Equal(1, m.Level(3, 9));          // the clifftop
    }

    [Fact]
    public void StackedStairsClimbOneLevelEachEvenPastAPond()
    {
        // Route 111: two short staircases, one above the other, with a pond up top. On a map that
        // is mostly land a pond is no sea, so it must not set level 0 and squash the ground below
        // it flat.
        var rows = Enumerable.Repeat("~~~~~~~~............", 8)
            .Append("....................")
            .Append("cccccccckccccccccccc")
            .Append("....................")
            .Append("cccccccckccccccccccc")
            .Concat(Enumerable.Repeat("....................", 100)).ToArray();
        var m = Solve(Grid(rows));
        Assert.Equal(0, m.Conflicts);
        Assert.Equal(0, m.Level(4, 20));                          // the bottom
        Assert.Equal((0, 1), (m.BottomLevel(8, 11), m.Level(8, 11)));
        Assert.Equal(1, m.Level(4, 10));                          // between the staircases
        Assert.Equal((1, 2), (m.BottomLevel(8, 9), m.Level(8, 9)));
        Assert.Equal(2, m.Level(12, 8));                          // the top, and its pond
        Assert.Equal(2, m.Level(2, 2));
    }

    [Fact]
    public void WithoutShapesTheMapIsFlat()
    {
        var g = Grid("..(^^)....", "..[..]....", "..{ck}....", "..........");
        var m = MapShape.Solve(g, TileShapes.Empty);
        Assert.Equal(0, m.Level(3, 1));
        Assert.Equal(0, MapShape.Flat(g).Level(3, 1));
    }

    [Fact]
    public void TheDemoRouteHasAClifftop()
    {
        var host = new EmeraldHost(FakeEmerald.Demo());
        var m = Solve(host.Grid!);
        Assert.Equal(0, m.Conflicts);
        Assert.Equal(0, m.Level(8, 9));          // the town
        // Route 101 is north of the town: its rows 10-16 are the buffer's rows -7..-1
        Assert.Equal(1, m.Level(14, 12 - 17));   // the clifftop
        Assert.Equal(0, m.Level(14, 15 - 17));   // below it
        Assert.Equal((0, 1), (m.BottomLevel(14, 14 - 17), m.Level(14, 14 - 17)));
    }
}
