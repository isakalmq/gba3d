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
    public void Route104sWoodsBouldersAndBuildings()
    {
        var d0 = new EmeraldHost(FakeEmerald.Demo()).Grid!;
        // the demo town with Route 104's tilesets, cleared to grass
        var g = new MapGrid(d0.Blocks.Select(b => (ushort)(b & ~(G.GridMetatileMask | G.GridCollisionMask) | 0x001)).ToArray(),
                            d0.Behaviors, d0.Width, d0.Height, d0.Connections, d0.Data, d0.PrimaryTileset, d0.Border,
                            D.Sym["gTileset_Rustboro"]);
        var tiles = new List<(int, int, int, int)>();
        // a patch of woods, 3x2: a small tree per tile
        for (int y = 1; y <= 2; y++)
        for (int x = 1; x <= 3; x++)
            tiles.Add((x, y, 0x0C7, 1));
        // a boulder in the sea, 2x2
        tiles.AddRange(new[] { (8, 1, 0x175, 1), (9, 1, 0x176, 1), (8, 2, 0x17D, 1), (9, 2, 0x17E, 1) });
        // the flower shop, 6x4: its roof's top row is walked behind, its door is open
        int[,] shop = { { 0x248, 0x249, 0x24A, 0x24B, 0x24C, 0x24D }, { 0x250, 0x251, 0x252, 0x253, 0x254, 0x255 },
                        { 0x258, 0x259, 0x25A, 0x25B, 0x25C, 0x25D }, { 0x260, 0x261, 0x262, 0x263, 0x264, 0x265 } };
        for (int j = 0; j < 4; j++)
        for (int i = 0; i < 6; i++)
            tiles.Add((2 + i, 6 + j, shop[j, i], (i, j) is (0, 0) or (2, 3) ? 0 : 1));
        g = With(g, tiles.ToArray());

        var objs = ObjectMap.Build(g).Objects;
        var woods = objs.Where(o => o.Kind == "forest").ToList();
        Assert.Equal(6, woods.Count);
        Assert.All(woods, o => Assert.Single(o.Footprint));
        Assert.Contains(MapFeatures.Find(g), f => f.Kind == FeatureKind.ForestTree && (f.X, f.Y) == (2, 2));
        Assert.True(MapFeatures.IsTreeTile(g, 3, 1));
        var boulder = Assert.Single(objs, o => o.Kind == "boulder");
        Assert.Equal(new TileRect(8, 1, 2, 2), boulder.FootprintBounds);
        Assert.Equal((8, 1), boulder.Anchor);
        var shopObj = Assert.Single(objs, o => o.Kind == "flower_shop");
        Assert.Equal("building", shopObj.Category);
        Assert.Equal(new TileRect(2, 6, 6, 4), shopObj.Bounds);
        Assert.All(shopObj.Role("door"), h => Assert.Equal(4, h.X / 2));
    }

    [Fact]
    public void NoObjectsWhereTheTilesetsArentClassified()
    {
        var g = new EmeraldHost(FakeEmerald.Demo()).Grid!;
        var indoor = new MapGrid(g.Blocks, g.Behaviors, g.Width, g.Height, g.Connections, g.Data, primaryTileset: 0x08123456, border: g.Border);
        Assert.Empty(ObjectMap.Build(indoor).Objects);
    }
}
