// Static map access: reads maps straight out of a ROM image, no emulator running. Used by the
// map viewer tool (tools/mapviewer). Layout structs follow the decomp (struct MapLayout,
// struct MapHeader); the metatile attribute table is shared with GridReader.
using System;
using System.Collections.Generic;
using System.Linq;

namespace Emerald.Bridge;

/// <summary>A ROM file as GBA bus memory (addresses 0x08000000 and up). Reads outside it give 0.</summary>
public sealed class RomImage(byte[] bytes) : IMemory
{
    public const uint Base = 0x08000000;
    public byte[] Bytes { get; } = bytes;
    public bool Contains(uint address, int length = 1) =>
        address >= Base && (long)address - Base + length <= Bytes.Length;
    public byte U8(uint a) => Contains(a) ? Bytes[a - Base] : (byte)0;
    public ushort U16(uint a) => (ushort)(U8(a) | U8(a + 1) << 8);
    public uint U32(uint a) => U16(a) | (uint)U16(a + 2) << 16;
    public byte[] Read(uint a, int length)
    {
        var r = new byte[length];
        for (int i = 0; i < length; i++) r[i] = U8(a + (uint)i);
        return r;
    }
}

/// <summary>What a tile means for walking, as the viewer's "walkable" layer shows it.</summary>
public enum WalkClass { Blocked = 0, Walkable = 1, Surfable = 2, Ledge = 3, Partial = 4 }

public sealed class StaticMap
{
    public int Group { get; init; }
    public int Num { get; init; }
    public string Name { get; init; } = "";
    public string Section { get; init; } = "";
    public int MapType { get; init; }
    public int LayoutId { get; init; }
    public int Width { get; init; }
    public int Height { get; init; }
    /// <summary>Raw map block per cell (Height x Width): metatile id | collision &lt;&lt; 10 | elevation &lt;&lt; 12.</summary>
    public ushort[] Blocks { get; init; } = [];
    public byte[] Behaviors { get; init; } = [];
    /// <summary>Metatile layer type (0 normal, 1 covered, 2 split) per cell.</summary>
    public byte[] LayerTypes { get; init; } = [];
    public uint PrimaryTileset { get; init; }
    public uint SecondaryTileset { get; init; }
    public ushort[] Border { get; init; } = [];

    int I(int x, int y) => y * Width + x;
    public int Metatile(int x, int y) => Blocks[I(x, y)] & G.GridMetatileMask;
    public int Collision(int x, int y) => (Blocks[I(x, y)] & G.GridCollisionMask) >> 10;
    public int Elevation(int x, int y) => Blocks[I(x, y)] >> G.GridElevationShift;
    public int Behavior(int x, int y) => Behaviors[I(x, y)];

    public WalkClass Classify(int x, int y, EmeraldData d)
    {
        if (Collision(x, y) != 0) return WalkClass.Blocked;
        int b = Behavior(x, y);
        string n = d.MbNames.TryGetValue(b, out var nm) ? nm : "";
        if (n.StartsWith("MB_IMPASSABLE_")) return WalkClass.Partial;
        if (n.StartsWith("MB_JUMP_")) return WalkClass.Ledge;
        return d.Surfable.Contains(b) ? WalkClass.Surfable : WalkClass.Walkable;
    }
}

public sealed class RomMaps
{
    public RomImage Rom { get; }
    public EmeraldData Data { get; }
    readonly GridReader _grids;

    public RomMaps(byte[] rom, EmeraldData? data = null)
    {
        Rom = new RomImage(rom);
        Data = data ?? EmeraldData.Load();
        _grids = new GridReader(Data);
        var code = new string(Enumerable.Range(0, 4).Select(i => (char)Rom.U8(Data.Sym["RomHeaderGameCode"] + (uint)i)).ToArray());
        if (code != Data.GameCode) throw new InvalidOperationException($"not a {Data.GameCode} ROM (game code \"{code}\")");
    }

    uint HeaderAddress(int group, int num)
    {
        uint table = Rom.U32(Data.Sym["gMapGroups"] + 4u * (uint)group);
        if (!Rom.Contains(table, 4)) return 0;
        uint h = Rom.U32(table + 4u * (uint)num);
        return Rom.Contains(h, 0x1C) ? h : 0;
    }

    /// <summary>Every map the ROM has a header for, in group order.</summary>
    public IEnumerable<(int group, int num, string name)> List() =>
        Data.Maps.OrderBy(kv => kv.Key.group).ThenBy(kv => kv.Key.num)
            .Where(kv => HeaderAddress(kv.Key.group, kv.Key.num) != 0)
            .Select(kv => (kv.Key.group, kv.Key.num, kv.Value));

    public StaticMap? Read(int group, int num)
    {
        uint h = HeaderAddress(group, num);
        if (h == 0) return null;
        uint layout = Rom.U32(h);
        if (!Rom.Contains(layout, 0x18)) return null;
        uint w = Rom.U32(layout), ht = Rom.U32(layout + 4), data = Rom.U32(layout + 0xC);
        if (w is 0 or > 0x200 || ht is 0 or > 0x200 || !Rom.Contains(data, (int)(w * ht * 2))) return null;
        var lut = _grids.Attributes(Rom, layout);
        var blocks = new ushort[w * ht];
        var beh = new byte[blocks.Length];
        var layers = new byte[blocks.Length];
        for (int i = 0; i < blocks.Length; i++)
        {
            blocks[i] = Rom.U16(data + 2u * (uint)i);
            int a = lut[blocks[i] & G.GridMetatileMask];
            beh[i] = (byte)(a & 0xFF);
            layers[i] = (byte)(a >> 12);
        }
        uint bp = Rom.U32(layout + 8);
        var border = Rom.Contains(bp, 8) ? Enumerable.Range(0, 4).Select(i => Rom.U16(bp + 2u * (uint)i)).ToArray() : [];
        int sec = Rom.U8(h + 0x14);
        return new StaticMap
        {
            Group = group, Num = num, Name = Data.MapName(group, num),
            Section = sec < Data.MapSections.Count ? Data.MapSections[sec] : $"MAPSEC_{sec}",
            MapType = Rom.U8(h + 0x17), LayoutId = Rom.U16(h + 0x12),
            Width = (int)w, Height = (int)ht, Blocks = blocks, Behaviors = beh, LayerTypes = layers,
            PrimaryTileset = Rom.U32(layout + 0x10), SecondaryTileset = Rom.U32(layout + 0x14), Border = border,
        };
    }
}
