// Draws a StaticMap's real graphics (metatiles from the tilesets, as the game composes them,
// bottom layer then top layer) to an RGBA image, plus a minimal PNG writer for it.
using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;

namespace Emerald.Bridge;

public sealed class MapRenderer(RomImage rom)
{
    public const int MetatileSize = 16, NumPalsInPrimary = 6;

    sealed class Tileset
    {
        public byte[][] Tiles = [];
        public uint[] Palette = new uint[16 * 16];     // RGBA bytes, little-endian packed
        public ushort[] Metatiles = [];                // 8 entries per metatile
    }

    readonly Dictionary<uint, Tileset?> _tilesets = new();

    Tileset? Load(uint addr)
    {
        if (_tilesets.TryGetValue(addr, out var cached)) return cached;
        if (!rom.Contains(addr, 0x18)) return _tilesets[addr] = null;
        var t = new Tileset();
        uint tiles = rom.U32(addr + 4), pals = rom.U32(addr + 8), metas = rom.U32(addr + 0xC);
        byte[] raw = rom.U8(addr) != 0 ? Lz77(tiles)
            : rom.Read(tiles, Math.Max(0, Math.Min(512 * 32, rom.Bytes.Length - (int)(tiles - RomImage.Base))));
        t.Tiles = new byte[raw.Length / 32][];
        for (int i = 0; i < t.Tiles.Length; i++)
        {
            var px = new byte[64];
            for (int j = 0; j < 32; j++) { px[2 * j] = (byte)(raw[i * 32 + j] & 0xF); px[2 * j + 1] = (byte)(raw[i * 32 + j] >> 4); }
            t.Tiles[i] = px;
        }
        for (int i = 0; i < 256; i++)
        {
            int c = rom.U16(pals + 2u * (uint)i);
            int r = (c & 31) * 255 / 31, g = (c >> 5 & 31) * 255 / 31, b = (c >> 10 & 31) * 255 / 31;
            t.Palette[i] = (uint)(r | g << 8 | b << 16 | 0xFF << 24);
        }
        int n = Math.Max(0, Math.Min(512 * 8, (rom.Bytes.Length - (int)(metas - RomImage.Base)) / 2));
        t.Metatiles = new ushort[n];
        for (int i = 0; i < n; i++) t.Metatiles[i] = rom.U16(metas + 2u * (uint)i);
        return _tilesets[addr] = t;
    }

    /// <summary>GBA BIOS LZ77 (type 0x10) at a ROM address; empty if it isn't one.</summary>
    byte[] Lz77(uint addr)
    {
        if (!rom.Contains(addr, 4) || rom.U8(addr) != 0x10) return [];
        int size = rom.U8(addr + 1) | rom.U8(addr + 2) << 8 | rom.U8(addr + 3) << 16;
        var o = new byte[size];
        uint p = addr + 4;
        int n = 0;
        while (n < size)
        {
            int flags = rom.U8(p++);
            for (int bit = 0; bit < 8 && n < size; bit++, flags <<= 1)
            {
                if ((flags & 0x80) == 0) { o[n++] = rom.U8(p++); continue; }
                int b0 = rom.U8(p++), b1 = rom.U8(p++);
                int len = (b0 >> 4) + 3, disp = ((b0 & 0xF) << 8 | b1) + 1;
                for (int k = 0; k < len && n < size; k++, n++) o[n] = n - disp >= 0 ? o[n - disp] : (byte)0;
            }
        }
        return o;
    }

    uint[] Metatile(Tileset? pri, Tileset? sec, int id)
    {
        var px = new uint[MetatileSize * MetatileSize];
        var set = id < G.MetatilesInPrimary ? pri : sec;
        Array.Fill(px, pri != null ? pri.Palette[0] : 0xFF000000);
        int local = id < G.MetatilesInPrimary ? id : id - G.MetatilesInPrimary;
        if (set == null || (local + 1) * 8 > set.Metatiles.Length) return px;
        for (int layer = 0; layer < 2; layer++)
        for (int q = 0; q < 4; q++)
        {
            int e = set.Metatiles[local * 8 + layer * 4 + q];
            int tile = e & 0x3FF, pal = e >> 12;
            bool hf = (e & 0x400) != 0, vf = (e & 0x800) != 0;
            var ts = tile < 512 ? pri : sec;
            int ti = tile < 512 ? tile : tile - 512;
            if (ts == null || ti >= ts.Tiles.Length) continue;
            var pset = pal < NumPalsInPrimary ? pri : sec;
            if (pset == null) continue;
            for (int y = 0; y < 8; y++)
            for (int x = 0; x < 8; x++)
            {
                int c = ts.Tiles[ti][(vf ? 7 - y : y) * 8 + (hf ? 7 - x : x)];
                if (c == 0) continue;
                px[(q / 2 * 8 + y) * MetatileSize + q % 2 * 8 + x] = pset.Palette[pal * 16 + c];
            }
        }
        return px;
    }

    /// <summary>The map as RGBA8 pixels, 16 per tile.</summary>
    public (int width, int height, byte[] rgba) Render(StaticMap m)
    {
        var pri = Load(m.PrimaryTileset);
        var sec = Load(m.SecondaryTileset);
        int w = m.Width * MetatileSize, h = m.Height * MetatileSize;
        var img = new byte[w * h * 4];
        var cache = new Dictionary<int, uint[]>();
        for (int my = 0; my < m.Height; my++)
        for (int mx = 0; mx < m.Width; mx++)
        {
            int id = m.Metatile(mx, my);
            if (!cache.TryGetValue(id, out var px)) cache[id] = px = Metatile(pri, sec, id);
            for (int y = 0; y < MetatileSize; y++)
            for (int x = 0; x < MetatileSize; x++)
            {
                uint c = px[y * MetatileSize + x];
                int o = ((my * MetatileSize + y) * w + mx * MetatileSize + x) * 4;
                img[o] = (byte)c; img[o + 1] = (byte)(c >> 8); img[o + 2] = (byte)(c >> 16); img[o + 3] = 255;
            }
        }
        return (w, h, img);
    }

    public static byte[] Png(int width, int height, byte[] rgba)
    {
        using var ms = new MemoryStream();
        ms.Write([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]);
        var ihdr = new byte[13];
        BE(ihdr, 0, (uint)width); BE(ihdr, 4, (uint)height);
        ihdr[8] = 8; ihdr[9] = 6;
        Chunk(ms, "IHDR", ihdr);
        using var z = new MemoryStream();
        using (var zs = new ZLibStream(z, CompressionLevel.Optimal, true))
            for (int y = 0; y < height; y++) { zs.WriteByte(0); zs.Write(rgba, y * width * 4, width * 4); }
        Chunk(ms, "IDAT", z.ToArray());
        Chunk(ms, "IEND", []);
        return ms.ToArray();
    }

    static void BE(byte[] b, int o, uint v) { b[o] = (byte)(v >> 24); b[o + 1] = (byte)(v >> 16); b[o + 2] = (byte)(v >> 8); b[o + 3] = (byte)v; }

    static void Chunk(Stream s, string type, byte[] data)
    {
        var head = new byte[8];
        BE(head, 0, (uint)data.Length);
        for (int i = 0; i < 4; i++) head[4 + i] = (byte)type[i];
        s.Write(head); s.Write(data);
        uint crc = 0xFFFFFFFF;
        foreach (var b in head.AsSpan(4)) crc = Crc[(crc ^ b) & 0xFF] ^ crc >> 8;
        foreach (var b in data) crc = Crc[(crc ^ b) & 0xFF] ^ crc >> 8;
        var tail = new byte[4];
        BE(tail, 0, ~crc);
        s.Write(tail);
    }

    static readonly uint[] Crc = MakeCrc();
    static uint[] MakeCrc()
    {
        var t = new uint[256];
        for (uint n = 0; n < 256; n++) { uint c = n; for (int k = 0; k < 8; k++) c = (c & 1) != 0 ? 0xEDB88320 ^ c >> 1 : c >> 1; t[n] = c; }
        return t;
    }
}
