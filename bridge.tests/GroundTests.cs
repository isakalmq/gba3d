// The ground classifier: the generated tile table (data/tiles_bpee.json) and GroundMap over
// the fake game's maps, which use the real metatile ids of Littleroot and Route 101.
using System.Linq;
using Emerald.Bridge;
using Xunit;

namespace Emerald.Bridge.Tests;

public class GroundTests
{
    const string General = "gTileset_General", Petalburg = "gTileset_Petalburg";
    static readonly EmeraldData D = EmeraldData.Load();

    static GroundKind[] Quads(int mt) => Enumerable.Range(0, 4).Select(q => D.Tiles.Ground(General, Petalburg, mt, q)).ToArray();
    static GroundKind[] All(GroundKind k) => new[] { k, k, k, k };

    [Fact]
    public void TheTileTableClassifiesLittlerootsTilesets()
    {
        Assert.True(D.Tiles.HasGround(General));
        Assert.True(D.Tiles.HasGround(Petalburg));
        Assert.Equal(All(GroundKind.Grass), Quads(0x001));
        Assert.Equal(All(GroundKind.Grass), Quads(0x00D));       // tall grass: on grass (the object layer's)
        Assert.Equal(All(GroundKind.Path), Quads(0x1D9));
        Assert.Equal(All(GroundKind.Path), Quads(0x1D0));        // an edge of the path: a 2px rim of grass
        Assert.Equal(All(GroundKind.Grass), Quads(0x004));       // flowers: on grass
        Assert.Equal(All(GroundKind.Grass), Quads(0x1DC));       // a tree's trunk: on grass
        Assert.Equal(All(GroundKind.Grass), Quads(0x087));       // a ledge: on grass
        Assert.Equal(All(GroundKind.Covered), Quads(0x003));     // a sign
        Assert.Equal(All(GroundKind.Dirt), Quads(0x201));        // the doorstep, drawn over grass
        Assert.Equal(All(GroundKind.Covered), Quads(0x248));     // a house's door
        // the roof's edge is drawn over grass: the ground is still there
        Assert.Equal(GroundKind.Grass, D.Tiles.Ground(General, Petalburg, 0x208, 0));
        // nothing is known of an unclassified tileset
        Assert.Equal(GroundKind.Unknown, D.Tiles.Ground("gTileset_Building", null, 0x001, 0));
        Assert.Equal(GroundKind.Unknown, D.Tiles.Ground(General, null, 0x201, 0));
    }

    [Fact]
    public void TheTileTableClassifiesRoute104sTilesets()
    {
        const string Rustboro = "gTileset_Rustboro";
        GroundKind[] Q(int mt) => Enumerable.Range(0, 4).Select(q => D.Tiles.Ground(General, Rustboro, mt, q)).ToArray();
        Assert.True(D.Tiles.HasGround(Rustboro));
        Assert.Equal(All(GroundKind.Sand), Q(0x124));          // the beach
        Assert.Equal(All(GroundKind.Rock), Q(0x089));          // a rock side
        Assert.Equal(All(GroundKind.Rock), Q(0x088));          // and one drawn over sand
        Assert.Equal(All(GroundKind.Stone), Q(0x0AF));         // stairs
        Assert.Equal(All(GroundKind.Dirt), Q(0x10C));          // berry soil
        Assert.Equal(All(GroundKind.Water), Q(0x170));         // the sea
        Assert.Equal(All(GroundKind.Water), Q(0x208));         // the big pond
        Assert.Equal(All(GroundKind.Boards), Q(0x26E));        // the pier, drawn over the sea
        Assert.Equal(All(GroundKind.Boards), Q(0x34E));        // a bridge over the pond
        Assert.Equal(All(GroundKind.Stone), Q(0x206));         // the flower shop's paving
        Assert.Equal(All(GroundKind.Grass), Q(0x0C7));         // the woods: on grass
        Assert.Equal(All(GroundKind.Covered), Q(0x262));       // the flower shop's door
    }

    [Fact]
    public void GroundClassNamesParse()
    {
        Assert.Equal(GroundKind.Grass, TileClasses.ParseKind("grass"));
        Assert.Equal(GroundKind.Water, TileClasses.ParseKind("water"));
        Assert.Throws<System.IO.InvalidDataException>(() => TileClasses.ParseKind("lava"));
        Assert.Throws<System.IO.InvalidDataException>(() => TileClasses.ParseKind("tall_grass"));   // not ground
        // every class the table uses is a GroundKind
        var t = TileClasses.Parse("{\"ground\":{\"classes\":{\"g\":\"grass\",\"p\":\"path\"},\"tilesets\":{\"X\":[\"gpgp\"]}}}");
        Assert.Equal(GroundKind.Path, t.Ground("X", null, 0, 3));
    }

    [Fact]
    public void TilesetsAreNamedByTheirAddress()
    {
        Assert.Equal(General, D.TilesetName(D.Sym[General]));
        Assert.Equal(Petalburg, D.TilesetName(D.Sym[Petalburg]));
        Assert.Null(D.TilesetName(0x08123456));
        var g = new EmeraldHost(FakeEmerald.Demo()).Grid!;
        Assert.Equal((General, Petalburg), (D.TilesetName(g.PrimaryTileset), D.TilesetName(g.SecondaryTileset)));
    }

    [Fact]
    public void GroundMapOfRoute101()
    {
        var g = new EmeraldHost(new FakeEmerald(FakeEmerald.Route101(), (10, 4))).Grid!;
        var gm = GroundMap.Build(g);
        Assert.True(gm.Classified);
        Assert.Equal(GroundKind.Path, gm.Main(7, 10));           // the path south-east of the sign
        Assert.Equal(GroundKind.Path, gm.Main(9, 0));            // and the one north to Oldale
        Assert.Equal(GroundKind.Grass, gm.Main(13, 10));         // tall grass
        Assert.Equal(GroundKind.Grass, gm.Main(4, 10));
        Assert.Equal(GroundKind.Grass, gm.Main(0, 0));           // under a tree
        Assert.Equal(GroundKind.Grass, gm.Main(4, 7));           // under a ledge
        Assert.Equal(GroundKind.Grass, gm.Main(5, 9));           // the sign: covered, filled from the grass around it
        var (w, h) = g.MapBounds;
        for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++)
        for (int q = 0; q < 4; q++)
            Assert.True(gm.At(x, y, q) is not (GroundKind.Unknown or GroundKind.Covered), $"({x}, {y}) quadrant {q}: {gm.At(x, y, q)}");
    }

    [Fact]
    public void GroundMapOfLittleroot()
    {
        var g = new EmeraldHost(FakeEmerald.Demo()).Grid!;
        var gm = GroundMap.Build(g, margin: 6);
        Assert.Equal(GroundKind.Dirt, gm.Main(5, 9));            // in front of Brendan's door
        Assert.Equal(GroundKind.Dirt, gm.Main(7, 15));           // and the lab's
        Assert.Equal(GroundKind.Water, gm.Main(14, 11));         // the pond, by its behavior
        // under Brendan's house: the grass around it, not the dirt in front of its door
        for (int y = 5; y <= 8; y++)
        for (int x = 2; x <= 6; x++)
        for (int q = 0; q < 4; q++)
            Assert.Equal(GroundKind.Grass, gm.At(x, y, q));
        Assert.Equal(GroundKind.Grass, gm.Main(6, 15));          // the lab's sign, beside its doorstep
        Assert.Equal(GroundKind.Grass, gm.Main(-10, -10));       // the border forest, beyond the buffer
        Assert.Equal((-G.MapOffset - 6) * 2, 2 * gm.X0);
        Assert.Equal(GroundKind.Unknown, gm.AtHalf(2 * gm.X0 - 1, 0));   // outside the grid
    }

    [Fact]
    public void UnclassifiedTilesetsHaveNoGround()
    {
        var g = new EmeraldHost(FakeEmerald.Demo()).Grid!;
        var indoor = new MapGrid(g.Blocks, g.Behaviors, g.Width, g.Height, g.Connections, g.Data,
                                 primaryTileset: 0x08123456, border: g.Border);
        var gm = GroundMap.Build(indoor);
        Assert.False(gm.Classified);
        Assert.Equal(GroundKind.Unknown, gm.Main(8, 9));
        Assert.Equal(GroundKind.Water, gm.Main(14, 11));         // water is water in any tileset
    }
}
