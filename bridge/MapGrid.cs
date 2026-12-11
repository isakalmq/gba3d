// Live map grid from the game's map buffer (gBackupMapLayout): per tile the metatile,
// collision bits, elevation and metatile behavior. Views build their world from it; it is
// re-read every frame, so runtime changes (doors, cut trees, setmetatile) show up at once.
// The grid and its reader live in the native bridge (native/src/map_grid.cpp).
using System;

namespace Emerald.Bridge;

public sealed class MapGrid
{
    public ushort[] Blocks { get; }     // Height x Width, buffer coords
    public byte[] Behaviors { get; }
    public int Width { get; }
    public int Height { get; }
    public int Connections { get; }     // bit0 south, bit1 north, bit2 west, bit3 east
    /// <summary>ROM address of the map's primary tileset (metatile ids below 512 come from it).</summary>
    public uint PrimaryTileset { get; }
    /// <summary>The layout's 2x2 border block, drawn by the game wherever the buffer has no map
    /// (GetBorderBlockAt); for most towns that's forest.</summary>
    public ushort[] Border { get; }
    readonly EmeraldData _d;
    internal GridHandle Handle { get; }

    public MapGrid(ushort[] blocks, byte[] behaviors, int width, int height, int connections, EmeraldData d,
                   uint primaryTileset = 0, ushort[]? border = null)
    {
        if (width < 0 || height < 0 || blocks.Length < width * height || behaviors.Length < width * height)
            throw new ArgumentException("blocks and behaviors must hold width x height tiles");
        if (border != null && border.Length < 4) throw new ArgumentException("the border is 4 blocks");
        Blocks = blocks; Behaviors = behaviors; Width = width; Height = height; Connections = connections; _d = d;
        PrimaryTileset = primaryTileset;
        Border = border ?? new ushort[] { G.GridUndefined, G.GridUndefined, G.GridUndefined, G.GridUndefined };
        Handle = new GridHandle(Native.Check(Native.br_grid_new(d.Native, blocks, behaviors, width, height, connections,
                                                                primaryTileset, border)));
    }

    /// <summary>A grid the native reader made.</summary>
    internal MapGrid(GridHandle h, EmeraldData d)
    {
        Handle = h;
        _d = d;
        Border = new ushort[4];
        Native.br_grid_info(h, out var w, out var ht, out var conn, out var primary, Border);
        Width = w; Height = ht; Connections = conn; PrimaryTileset = primary;
        Blocks = new ushort[w * ht];
        Behaviors = new byte[w * ht];
        unsafe
        {
            new ReadOnlySpan<ushort>((void*)Native.br_grid_blocks(h), Blocks.Length).CopyTo(Blocks);
            new ReadOnlySpan<byte>((void*)Native.br_grid_behaviors(h), Behaviors.Length).CopyTo(Behaviors);
        }
    }

    public EmeraldData Data => _d;

    // -- cell queries (buffer coords) ------------------------------------------
    public ushort Block(int bx, int by) => Blocks[by * Width + bx];
    public int Collision(int bx, int by) => Native.br_grid_collision(Handle, bx, by);
    public int Elevation(int bx, int by) => Native.br_grid_elevation(Handle, bx, by);
    public int BehaviorAt(int bx, int by) => Native.br_grid_behavior(Handle, bx, by);
    public int Metatile(int bx, int by) => Native.br_grid_metatile(Handle, bx, by);

    /// <summary>The metatile the game draws at (bx, by): the map buffer, or the border block
    /// outside it (GetMapGridBlockAt / GetBorderBlockAt in fieldmap.c).</summary>
    public int DrawnMetatile(int bx, int by) => Native.br_grid_drawn_metatile(Handle, bx, by);

    public bool Defined(int bx, int by) => Native.br_grid_defined(Handle, bx, by) != 0;

    /// <summary>(width, height) of the map proper, in map coordinates.</summary>
    public (int w, int h) MapBounds => (Width - 2 * G.MapOffset - 1, Height - 2 * G.MapOffset);

    // map-coordinate conveniences for views
    public int CollisionAt(int x, int y) => Collision(x + G.MapOffset, y + G.MapOffset);
    public int ElevationAt(int x, int y) => Elevation(x + G.MapOffset, y + G.MapOffset);
    public int BehaviorAtMap(int x, int y) => BehaviorAt(x + G.MapOffset, y + G.MapOffset);
    public int MetatileAt(int x, int y) => Metatile(x + G.MapOffset, y + G.MapOffset);
    public int DrawnMetatileAt(int x, int y) => DrawnMetatile(x + G.MapOffset, y + G.MapOffset);
    public bool DefinedAt(int x, int y) => Defined(x + G.MapOffset, y + G.MapOffset);
    public bool InBuffer(int x, int y)
    {
        int bx = x + G.MapOffset, by = y + G.MapOffset;
        return bx >= 0 && bx < Width && by >= 0 && by < Height;
    }
}

/// <summary>Reads MapGrid from memory, caching the metatile attribute table per tileset pair.</summary>
public sealed class GridReader
{
    readonly EmeraldData _d;
    readonly GridReaderHandle _h;

    public GridReader(EmeraldData d)
    {
        _d = d;
        _h = new GridReaderHandle(Native.Check(Native.br_grid_reader_new(d.Native)));
    }

    public MapGrid? Read(IMemory mem)
    {
        var g = CallbackMemory.Use(mem, m => Native.CheckOrNull(Native.br_grid_read(_h, m)));
        return g == IntPtr.Zero ? null : new MapGrid(new GridHandle(g), _d);
    }
}
