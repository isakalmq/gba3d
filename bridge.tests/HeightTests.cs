// Height maps: the format (data/heights/bpee/*.txt, kept by hand) and HeightMap over the fake
// game's Route 101, which is the real layout and so has the real height map.
using System;
using System.Linq;
using Emerald.Bridge;
using Xunit;

namespace Emerald.Bridge.Tests;

public class HeightTests
{
    static HeightMap Of(string text) => HeightMap.FromFile(HeightFile.Parse(text));

    [Fact]
    public void TokensParse()
    {
        Assert.Equal(new HeightCell(1.5f), HeightFile.ParseToken("1.5"));
        Assert.Equal(new HeightCell(-0.5f), HeightFile.ParseToken("-0.5"));
        Assert.Equal(Rise.North, HeightFile.ParseToken("^").Rise);
        Assert.Equal(Rise.East, HeightFile.ParseToken(">").Rise);
        var outer = HeightFile.ParseToken("nw");
        Assert.Equal((Rise.North | Rise.West, false, true), (outer.Rise, outer.Inner, outer.IsCorner));
        var inner = HeightFile.ParseToken("SE");
        Assert.Equal((Rise.South | Rise.East, true), (inner.Rise, inner.Inner));
        Assert.False(HeightFile.ParseToken("^").IsCorner);
        foreach (var bad in new[] { "0.3", "x", "Nw", "nn" })
            Assert.Throws<System.IO.InvalidDataException>(() => HeightFile.ParseToken(bad));
    }

    [Fact]
    public void FilesParseWithCommentsAndADeck()
    {
        var f = HeightFile.Parse("# a bridge\n1 1 1\n0 0 0 # water\n1 1 1\ndeck:\n. . .\n1 1 1\n. . .\n");
        Assert.Equal((3, 3), (f.Width, f.Height));
        var m = HeightMap.FromFile(f);
        Assert.Equal(0f, m.Tile(1, 1));
        Assert.Equal(1f, m.Deck(1, 1));
        Assert.Null(m.Deck(1, 0));
        Assert.Throws<System.IO.InvalidDataException>(() => HeightFile.Parse("1 1\n1\n"));
    }

    [Fact]
    public void ARunOfTransitionsSharesItsRise()
    {
        // a rock side three rows tall, rising 1 to the north
        var m = Of("1 1\n^ ^\n^ ^\n^ ^\n0 0\n");
        Assert.Equal((0f, 1f, 2 / 3f, 1f), m.Span(0, 1));
        Assert.Equal((0f, 1f, 0f, 1 / 3f), m.Span(1, 3));
        Assert.Equal(1f, m.At(0.5f, 1f), 4);           // the top of the run
        Assert.Equal(0.5f, m.Tile(0, 2), 4);            // its middle
        Assert.Equal(0f, m.At(0.5f, 4f), 4);            // its foot
        Assert.Equal(1f, m.Tile(0, 0));
        Assert.Equal(1f, m.Tile(0, -3));                // beyond the map: its edge
    }

    [Fact]
    public void CornersRiseTowardsTheirDiagonal()
    {
        // an outer corner: the high ground's south-east corner; an inner one: the low ground's
        // north-west corner
        var m = Of("0.5 0.5 < 0\n0.5 0.5 < 0\n^ ^ nw 0\n0 0 0 0\n");
        var outer = HeightFile.ParseToken("nw");
        Assert.Equal(1f, HeightMap.Progress(outer, 0, 0));
        Assert.Equal(0f, HeightMap.Progress(outer, 1, 0));    // only the diagonal is high
        var inner = HeightFile.ParseToken("NW");
        Assert.Equal(1f, HeightMap.Progress(inner, 1, 0));    // both sides next to it are
        Assert.Equal(0f, HeightMap.Progress(inner, 1, 1));
        Assert.Equal((0f, 0.5f), (m.Span(2, 2).Low, m.Span(2, 2).High));   // from the run beside it
        Assert.Equal(0.5f, m.At(2f, 2f), 4);
        Assert.Equal(0f, m.At(3f, 2f), 4);
    }

    [Fact]
    public void ARunEndingOnAnotherTransitionTakesItsMiddle()
    {
        // an east face (rising west) meeting a south face (rising north), as in a mountain
        var m = Of("2 2 2\n2 < ^\n0 0 0\n");
        Assert.Equal((0f, 2f), (m.Span(2, 1).Low, m.Span(2, 1).High));
        Assert.Equal((1f, 2f), (m.Span(1, 1).Low, m.Span(1, 1).High));   // to the face's middle
        Assert.Equal(1.5f, m.Tile(1, 1), 4);
    }

    [Fact]
    public void ARunGoingOffTheMapRisesOneLevel()
    {
        // a south face and its corner on the map's top row, the plateau above them off the map
        var m = Of("^ nw 3\n3 3 3\n");
        Assert.Equal((3f, 4f), (m.Span(0, 0).Low, m.Span(0, 0).High));
        Assert.Equal((3f, 4f), (m.Span(1, 0).Low, m.Span(1, 0).High));
    }

    [Fact]
    public void Route101HasItsHeightMap()
    {
        var g = new EmeraldHost(new FakeEmerald(FakeEmerald.Route101(), (10, 4))).Grid!;
        Assert.Equal("Route101", g.Data.LayoutName(g.Layout));
        var m = HeightMap.Build(g);
        Assert.Equal("Route101", m.Layout);
        Assert.Equal(0f, m.Tile(10, 18));                  // the south, to Littleroot
        Assert.Equal(0.5f, m.Tile(10, 10));                // between the two lines of ledges
        Assert.Equal(1f, m.Tile(10, 3));                   // the north, to Oldale
        // a ledge: a transition rising 0.5 away from its drop
        var ledge = m.Cell(8, 6);
        Assert.Equal(Rise.North, ledge.Rise);
        Assert.Equal((0.5f, 1f), (m.Span(8, 6).Low, m.Span(8, 6).High));
        Assert.Equal(1f, m.At(8.5f, 6f), 4);
        Assert.Equal(0.5f, m.At(8.5f, 7f), 4);
        Assert.Equal(1f, m.Tile(10, -5));                  // the strip of Oldale above: the edge's height
    }

    [Fact]
    public void MapsWithoutAHeightMapUseTheGamesElevations()
    {
        var g = new EmeraldHost(FakeEmerald.Demo()).Grid!;
        var m = HeightMap.Build(g);
        Assert.Null(m.Layout);
        Assert.Equal(0f, m.Tile(8, 9));
        Assert.Equal(HeightMap.FromElevation(g.ElevationAt(14, 11)), m.Tile(14, 11));
    }

    [Fact]
    public void EveryHeightMapParses()
    {
        var names = typeof(HeightMap).Assembly.GetManifestResourceNames().Where(n => n.StartsWith("heights/bpee/")).ToList();
        Assert.Contains("heights/bpee/Route101.txt", names);
        foreach (var n in names)
        {
            var layout = n["heights/bpee/".Length..^".txt".Length];
            var f = HeightFile.Load("bpee", layout)!;
            var m = HeightMap.FromFile(f, layout);
            for (int y = 0; y < f.Height; y++)
            for (int x = 0; x < f.Width; x++)
            {
                Assert.True(float.IsFinite(m.Tile(x, y)), $"{layout} ({x}, {y})");
                if (!m.Cell(x, y).IsFlat)
                    Assert.True(m.Span(x, y).High > m.Span(x, y).Low, $"{layout} ({x}, {y}) doesn't rise");
            }
        }
    }
}
