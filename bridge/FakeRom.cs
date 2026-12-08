// A tiny synthetic ROM image (two maps, one tileset) laid out like the real one, so the map
// viewer and its tests run without a ROM. Only the structures RomMaps/MapRenderer read exist.
using System;

namespace Emerald.Bridge;

public static class FakeRom
{
    public static byte[] Build(EmeraldData? d = null)
    {
        d ??= EmeraldData.Load();
        var rom = new byte[0x500000];
        void W16(uint a, int v) { rom[a - RomImage.Base] = (byte)v; rom[a - RomImage.Base + 1] = (byte)(v >> 8); }
        void W32(uint a, uint v) { W16(a, (int)(v & 0xFFFF)); W16(a + 2, (int)(v >> 16)); }
        for (int i = 0; i < 4; i++) rom[d.Sym["RomHeaderGameCode"] - RomImage.Base + i] = (byte)d.GameCode[i];

        const uint headers = 0x08491000, layouts = 0x08492000, mapData = 0x08493000,
                   tileset = 0x08494000, tiles = 0x08494100, pal = 0x08495000, metas = 0x08495200, attrs = 0x08496000,
                   border = 0x08497000;
        uint groupAddr = d.Sym["gMapGroups"];
        W32(groupAddr, headers + 0x100);           // gMapGroups[0] -> group 0's array of header pointers
        W32(headers + 0x100, headers);
        W32(headers + 0x104, headers + 0x40);

        // tileset: uncompressed; tile 1..4 are solid colours 1..4, tile 5 a checkerboard of colour 2
        rom[tileset - RomImage.Base] = 0;
        W32(tileset + 4, tiles); W32(tileset + 8, pal); W32(tileset + 0xC, metas); W32(tileset + 0x10, attrs);
        for (int t = 1; t <= 5; t++)
            for (int p = 0; p < 32; p++)
            {
                int lo = t == 5 ? ((p / 4 + p) % 2 == 0 ? 2 : 4) : t, hi = t == 5 ? ((p / 4 + p) % 2 == 0 ? 4 : 2) : t;
                rom[tiles - RomImage.Base + (uint)(t * 32 + p)] = (byte)(lo | hi << 4);
            }
        int Rgb(int r, int g, int b) => r | g << 5 | b << 10;
        int[] colours = { Rgb(4, 6, 8), Rgb(10, 24, 8), Rgb(6, 12, 28), Rgb(20, 14, 8), Rgb(14, 14, 16) };
        for (int i = 0; i < colours.Length; i++) W16(pal + 2u * (uint)i, colours[i]);
        // metatiles: 0 grass, 1 water, 2 wall, 3 path, 4 tall grass, 5 ledge (all-4 tile entries per layer)
        int[] tileFor = { 1, 2, 4, 3, 5, 3 };
        for (int m = 0; m < 6; m++)
            for (int e = 0; e < 8; e++) W16(metas + (uint)(m * 16 + e * 2), e < 4 ? tileFor[m] : (m == 4 ? 5 : 0));
        void Behavior(int meta, string name) => W16(attrs + 2u * (uint)meta, d.Mb[name]);
        Behavior(1, "MB_POND_WATER"); Behavior(4, "MB_TALL_GRASS"); Behavior(5, "MB_JUMP_SOUTH");

        W16(border, 0); W16(border + 2, 0); W16(border + 4, 0); W16(border + 6, 0);
        uint data = mapData;
        void Layout(uint at, int w, int h)
        {
            W32(at, (uint)w); W32(at + 4, (uint)h); W32(at + 8, border); W32(at + 0xC, data);
            W32(at + 0x10, tileset); W32(at + 0x14, 0);
        }
        void Header(uint at, uint layout, int section)
        {
            W32(at, layout);
            rom[at - RomImage.Base + 0x14] = (byte)section;
            rom[at - RomImage.Base + 0x17] = 2;   // city
        }

        // map 0: 24x16 town: walls round the edge, a pond, a path, tall grass, a ledge, a raised terrace
        const int w0 = 24, h0 = 16;
        Layout(layouts, w0, h0); Header(headers, layouts, 0);
        for (int y = 0; y < h0; y++)
            for (int x = 0; x < w0; x++)
            {
                int meta = 0, coll = 0, elev = 3;
                if (x is 0 or w0 - 1 || y is 0 or h0 - 1) { meta = 2; coll = 1; }
                else if (x is >= 15 and <= 20 && y is >= 3 and <= 8) meta = 1;
                else if (y == 11 || x == 6 && y >= 6) meta = 3;
                else if (x is >= 2 and <= 7 && y is >= 2 and <= 4) meta = 4;
                else if (y == 9 && x is >= 9 and <= 13) meta = 5;
                if (meta == 1) { coll = 0; }
                if (x is >= 9 and <= 13 && y is >= 2 and <= 7) { elev = 4; if (x == 9 || y == 2) { meta = 2; coll = 1; } }
                W16(data + 2u * (uint)(y * w0 + x), meta | coll << 10 | elev << 12);
            }
        data += 2u * w0 * h0;
        // map 1: 10x8 room
        const int w1 = 10, h1 = 8;
        Layout(layouts + 0x20, w1, h1); Header(headers + 0x40, layouts + 0x20, 1);
        for (int y = 0; y < h1; y++)
            for (int x = 0; x < w1; x++)
            {
                bool wall = x is 0 or w1 - 1 || y is 0 or h1 - 1;
                W16(data + 2u * (uint)(y * w1 + x), (wall ? 2 : 3) | (wall ? 1 : 0) << 10 | 3 << 12);
            }
        return rom;
    }
}
