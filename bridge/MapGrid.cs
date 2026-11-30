// Live map grid from the game's map buffer (gBackupMapLayout): per tile the metatile,
// collision bits, elevation and metatile behavior. Views build their world from it; it is
// re-read every frame, so runtime changes (doors, cut trees, setmetatile) show up at once.
using System;
using System.Collections.Generic;

namespace Emerald.Bridge;

public sealed class MapGrid
{
    public ushort[] Blocks { get; }     // Height x Width, buffer coords
    public byte[] Behaviors { get; }
    public int Width { get; }
    public int Height { get; }
    public int Connections { get; }     // bit0 south, bit1 north, bit2 west, bit3 east
    readonly EmeraldData _d;

    public MapGrid(ushort[] blocks, byte[] behaviors, int width, int height, int connections, EmeraldData d)
    {
        Blocks = blocks; Behaviors = behaviors; Width = width; Height = height; Connections = connections; _d = d;
    }

    public EmeraldData Data => _d;

    // -- cell queries (buffer coords) ------------------------------------------
    bool Inside(int bx, int by) => bx >= 0 && bx < Width && by >= 0 && by < Height;
    public ushort Block(int bx, int by) => Blocks[by * Width + bx];

    public int Collision(int bx, int by)
    {
        if (!Inside(bx, by)) return 1;
        int b = Block(bx, by);
        return b == G.GridUndefined ? 1 : (b & G.GridCollisionMask) >> 10;
    }

    public int Elevation(int bx, int by)
    {
        if (!Inside(bx, by)) return 0;
        int b = Block(bx, by);
        return b == G.GridUndefined ? 0 : b >> G.GridElevationShift;
    }

    public int BehaviorAt(int bx, int by) => Inside(bx, by) ? Behaviors[by * Width + bx] : 0;

    /// <summary>(width, height) of the map proper, in map coordinates.</summary>
    public (int w, int h) MapBounds => (Width - 2 * G.MapOffset - 1, Height - 2 * G.MapOffset);

    // map-coordinate conveniences for views
    public int CollisionAt(int x, int y) => Collision(x + G.MapOffset, y + G.MapOffset);
    public int ElevationAt(int x, int y) => Elevation(x + G.MapOffset, y + G.MapOffset);
    public int BehaviorAtMap(int x, int y) => BehaviorAt(x + G.MapOffset, y + G.MapOffset);
    public bool InBuffer(int x, int y) => Inside(x + G.MapOffset, y + G.MapOffset);
}

/// <summary>Reads MapGrid from memory, caching the metatile attribute table per tileset pair.</summary>
public sealed class GridReader(EmeraldData d)
{
    readonly Dictionary<(uint, uint), ushort[]> _attrCache = new();

    ushort[] Attributes(IMemory mem, uint layout)
    {
        uint primary = mem.U32(layout + 0x10), secondary = mem.U32(layout + 0x14);
        if (_attrCache.TryGetValue((primary, secondary), out var lut)) return lut;
        lut = new ushort[G.MetatilesTotal];
        foreach (var (baseIdx, ts) in new[] { (0, primary), (G.MetatilesInPrimary, secondary) })
        {
            if (ts == 0) continue;
            uint attrs = mem.U32(ts + 0x10);
            if (attrs == 0) continue;
            var raw = mem.Read(attrs, G.MetatilesInPrimary * 2);
            for (int i = 0; i < G.MetatilesInPrimary; i++) lut[baseIdx + i] = (ushort)(raw[2 * i] | raw[2 * i + 1] << 8);
        }
        return _attrCache[(primary, secondary)] = lut;
    }

    public MapGrid? Read(IMemory mem)
    {
        var S = d.Sym;
        uint bml = S["gBackupMapLayout"];
        uint w = mem.U32(bml), h = mem.U32(bml + 4), ptr = mem.U32(bml + 8);
        if (w is 0 or > 0x200 || h is 0 or > 0x200 || ptr is < 0x02000000 or >= 0x02040000) return null;
        var raw = mem.Read(ptr, (int)(w * h * 2));
        var blocks = new ushort[w * h];
        var behaviors = new byte[w * h];
        var lut = Attributes(mem, mem.U32(S["gMapHeader"]));
        for (int i = 0; i < blocks.Length; i++)
        {
            blocks[i] = (ushort)(raw[2 * i] | raw[2 * i + 1] << 8);
            behaviors[i] = (byte)(lut[Math.Min(blocks[i] & G.GridMetatileMask, G.MetatilesTotal - 1)] & 0xFF);
        }
        return new MapGrid(blocks, behaviors, (int)w, (int)h, mem.U8(S["sMapConnectionFlags"]), d);
    }
}
