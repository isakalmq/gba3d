// The object layer: the generated labels (data/tiles_bpee.json) and ObjectMap over the fake
// game's maps, which use the real metatiles of Littleroot, Route 101 and Oldale's buildings.
using System.Collections.Generic;
using System.Linq;
using Emerald.Bridge;
using Xunit;

namespace Emerald.Bridge.Tests;

public class ObjectTests
{
    const string General = "gTileset_General", Petalburg = "gTileset_Petalburg";
    static readonly EmeraldData D = EmeraldData.Load();

    static ObjectLabel? Label(int mt, int layer, int q) => D.Tiles.Object(General, Petalburg, mt, layer, q);

    static MapGrid With(MapGrid g, params (int x, int y, int mt, int col)[] tiles)
    {
        var blocks = (ushort[])g.Blocks.Clone();
        foreach (var (x, y, mt, col) in tiles)
        {
            int k = (y + G.MapOffset) * g.Width + x + G.MapOffset;
            blocks[k] = (ushort)(blocks[k] & ~(G.GridMetatileMask | G.GridCollisionMask) | mt | col << 10);
        }
        return new MapGrid(blocks, g.Behaviors, g.Width, g.Height, g.Connections, g.Data, g.PrimaryTileset, g.Border, g.SecondaryTileset);
    }

    [Fact]
    public void TheTileTableLabelsObjectsInBothLayers()
    {
        Assert.Equal(new ObjectLabel("tree", "root"), Label(0x1DC, 0, 0));      // a tree's left trunk
        Assert.Equal(new ObjectLabel("tree", "tip"), Label(0x1DC, 1, 3));       // the next tree's canopy tip, drawn over it
        Assert.Equal(new ObjectLabel("sign", null), Label(0x003, 0, 0));
        Assert.Equal(new ObjectLabel("flowers", null), Label(0x004, 1, 0));     // flowers: the top layer, over grass
        Assert.Null(Label(0x004, 0, 0));
        Assert.Equal(new ObjectLabel("tall_grass", null), Label(0x00D, 0, 0));
        Assert.Null(Label(0x001, 0, 0));                                          // plain grass: nothing
        Assert.Equal(new ObjectLabel("building", "door"), Label(0x061, 0, 2));    // the Center's and Mart's door: shared
        Assert.Equal(new ObjectLabel("littleroot_house", "door"), Label(0x248, 0, 0));
        // Oldale's Mart roof corner drawn over a tree's trunk: both, one per layer
        Assert.Equal("tree", Label(0x285, 0, 0)!.Kind);
        Assert.Equal("mart", Label(0x285, 1, 2)!.Kind);
        Assert.Equal("building", D.Tiles.Category("mart"));
        Assert.Equal((2, 2), D.Tiles.Kinds["tree"].Unit);
        Assert.Equal((7, 5), D.Tiles.Kinds["lab"].Size);
    }

    [Fact]
    public void LittlerootsObjectsStandOnTheirBlockedTiles()
    {
        var g = new EmeraldHost(FakeEmerald.Demo()).Grid!;
        var objs = ObjectMap.Build(g).Objects;
        var houses = objs.Where(o => o.Kind == "littleroot_house").OrderBy(o => o.Bounds.X).ToList();
        Assert.Equal(2, houses.Count);
        // the whole house, its roof row included; it stands on the four rows below the roof
        Assert.Equal(new TileRect(2, 4, 5, 5), houses[0].Bounds);
        Assert.Equal(new TileRect(2, 5, 5, 4), houses[0].FootprintBounds);
        Assert.All(houses[0].Role("door"), h => Assert.Equal((5, 8), (h.X >> 1, h.Y >> 1)));   // Brendan's door
        Assert.All(houses[1].Role("door"), h => Assert.Equal((14, 8), (h.X >> 1, h.Y >> 1)));  // May's
        var lab = Assert.Single(objs, o => o.Kind == "lab");
        Assert.Equal(new TileRect(3, 11, 7, 4), lab.FootprintBounds);
        Assert.Equal(3, objs.Count(o => o.Kind == "sign"));
        Assert.Contains(objs, o => o.Kind == "flowers" && o.Footprint.SequenceEqual(new[] { (3, 16) }));
    }

    [Fact]
    public void ForestsSplitIntoTrees()
    {
        var g = new EmeraldHost(FakeEmerald.Demo()).Grid!;
        var trees = ObjectMap.Build(g, margin: 6).Objects.Where(o => o.Kind == "tree").ToList();
        // every tree is 2x2, canopy over trunk, anchored at its root
        var corner = Assert.Single(trees, t => t.Anchor == (0, 1));
        Assert.Equal(new TileRect(0, 0, 2, 2), corner.FootprintBounds);
        Assert.All(trees.Where(t => t.Bounds.Y > -12 && t.Bounds.Y < 20 && t.Footprint.Count == 4),
                   t => Assert.Equal(new TileRect(t.Anchor!.Value.X, t.Anchor.Value.Y - 1, 2, 2), t.FootprintBounds));
        // the border forest's half tree beside the map's corner tree is its own, not the corner's
        Assert.DoesNotContain(trees, t => t != corner && t.Tiles.Contains((0, 1)));
    }

    [Fact]
    public void ThePokemonCenterAndMartAreToldApartByTheirTiles()
    {
        var host = new EmeraldHost(FakeEmerald.Demo());
        BridgeTests.WalkToOldale(host, new List<FrameResult>());
        var g = host.Grid!;
        var objs = ObjectMap.Build(g).Objects.Where(o => o.Category == "building").ToList();
        // they share their walls and doors; the Mart's bottom-left corner is the Center's own tile
        var pc = Assert.Single(objs, o => o.Kind == "pokemon_center");
        var mart = Assert.Single(objs, o => o.Kind == "mart");
        Assert.Equal(new TileRect(3, 2, 4, 4), pc.Bounds);
        Assert.Equal(new TileRect(8, 2, 4, 4), mart.Bounds);
        Assert.Equal(new TileRect(8, 3, 4, 3), mart.FootprintBounds);
        Assert.Single(objs, o => o.Kind == "oldale_house");

        // Oldale's Mart: its roof's corner is drawn over a tree, which is what blocks that tile;
        // the Mart doesn't stand there, the tree does
        var over = With(g, (11, 1, 0x1D4, 1), (12, 1, 0x1D5, 1), (11, 2, 0x285, 1), (12, 2, 0x1E5, 1));
        var all = ObjectMap.Build(over).Objects;
        var mart2 = Assert.Single(all, o => o.Kind == "mart");
        Assert.Contains((11, 2), mart2.Tiles);
        Assert.DoesNotContain((11, 2), mart2.Footprint);
        Assert.Equal(new TileRect(8, 3, 4, 3), mart2.FootprintBounds);
        Assert.Contains(all, o => o.Kind == "tree" && o.Anchor == (11, 2));
    }

    [Fact]
    public void NoObjectsWhereTheTilesetsArentClassified()
    {
        var g = new EmeraldHost(FakeEmerald.Demo()).Grid!;
        var indoor = new MapGrid(g.Blocks, g.Behaviors, g.Width, g.Height, g.Connections, g.Data, primaryTileset: 0x08123456, border: g.Border);
        Assert.Empty(ObjectMap.Build(indoor).Objects);
    }
}
