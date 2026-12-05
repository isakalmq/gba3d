// The GBA's picture, worked out from its video state (I/O registers line by line, VRAM, OAM,
// palette RAM), to tell a client how the game's screen shows the field while the game reworks
// it (a battle transition): where each screen pixel's field picture comes from, how bright it
// is, and where something else covers it. Nothing here knows which game runs; the game layer
// says which layers are the field and what its HBlank interrupt writes.
using System;
using System.Collections.Generic;
using System.Linq;

namespace Emerald.Bridge;

/// <summary>GBA hardware constants: memory regions and I/O register offsets.</summary>
public static class Gba
{
    public const int Width = 240, Height = 160;
    public const uint Io = 0x04000000, Palette = 0x05000000, Vram = 0x06000000, Oam = 0x07000000;
    public const int IoSize = 0x400;

    // I/O register offsets (bytes from Io)
    public const int DISPCNT = 0x00, BG0CNT = 0x08, BG0HOFS = 0x10, BG0VOFS = 0x12;
    public const int WIN0H = 0x40, WIN1H = 0x42, WIN0V = 0x44, WIN1V = 0x46, WININ = 0x48, WINOUT = 0x4A;
    public const int MOSAIC = 0x4C, BLDCNT = 0x50, BLDALPHA = 0x52, BLDY = 0x54;
    public const int DMA0SAD = 0xB0, DmaStride = 12;

    public static int BgCnt(int bg) => BG0CNT + 2 * bg;
    public static int BgHofs(int bg) => BG0HOFS + 4 * bg;
    public static int BgVofs(int bg) => BG0VOFS + 4 * bg;

    /// <summary>A 15-bit BGR colour as 8-bit R, G, B.</summary>
    public static (byte R, byte G, byte B) Rgb(int c) =>
        ((byte)((c & 31) * 255 / 31), (byte)(((c >> 5) & 31) * 255 / 31), (byte)(((c >> 10) & 31) * 255 / 31));
}

/// <summary>The video registers as each of the 160 lines was drawn. The values in I/O memory
/// after a frame are the ones the frame ended with; a register that HBlank DMA or the HBlank
/// interrupt rewrites line by line got each line's value at the HBlank before it.</summary>
public sealed class ScanlineRegisters
{
    readonly ushort[][] _lines = new ushort[Gba.Height][];

    public ushort this[int line, int reg] => _lines[line][reg >> 1];

    /// <param name="hblankWrites">What the game's HBlank interrupt writes after a line is drawn
    /// (register offset, value), for the next line; null if it has no HBlank handler.</param>
    public static ScanlineRegisters Read(IMemory mem, Func<int, IEnumerable<(int Reg, ushort Value)>>? hblankWrites = null)
    {
        var io = mem.Read(Gba.Io, 0x60);   // the video registers
        var regs = new ScanlineRegisters();
        var hdma = HBlankDmas(mem);
        for (int y = 0; y < Gba.Height; y++)
        {
            var line = new ushort[0x30];
            for (int i = 0; i < line.Length; i++) line[i] = (ushort)(io[2 * i] | io[2 * i + 1] << 8);
            // line 0 gets what the frame started with, which the HBlank writers set up from
            // the same source: take their first values for it
            int src = Math.Max(0, y - 1);
            foreach (var (reg, value) in hdma.SelectMany(d => d(src))) if (reg < 0x60) line[reg >> 1] = value;
            if (hblankWrites != null)
                foreach (var (reg, value) in hblankWrites(src)) if (reg < 0x60) line[reg >> 1] = value;
            regs._lines[y] = line;
        }
        return regs;
    }

    /// <summary>The DMA channels running at HBlank into video registers: for each, what its
    /// transfer after line n writes. A transfer of Count units goes from the source (which
    /// moves on with each unit, as DMA_SRC_INC) to the destination register (fixed, or moving
    /// on and reloaded each time).</summary>
    static List<Func<int, IEnumerable<(int, ushort)>>> HBlankDmas(IMemory mem)
    {
        var outp = new List<Func<int, IEnumerable<(int, ushort)>>>();
        for (int ch = 0; ch < 4; ch++)
        {
            uint b = Gba.Io + Gba.DMA0SAD + (uint)(ch * Gba.DmaStride);
            uint sad = mem.U32(b), dad = mem.U32(b + 4);
            int count = mem.U16(b + 8), cnt = mem.U16(b + 10);
            bool enabled = (cnt & 0x8000) != 0, hblank = ((cnt >> 12) & 3) == 2, wide = (cnt & 0x400) != 0;
            int destMode = (cnt >> 5) & 3, srcMode = (cnt >> 7) & 3;
            if (!enabled || !hblank || dad < Gba.Io || dad >= Gba.Io + 0x60) continue;
            if (count == 0) count = ch == 3 ? 0x10000 : 0x4000;
            count = Math.Min(count, 8);
            int unit = wide ? 4 : 2;
            outp.Add(n => Transfer(mem, sad, dad, count, unit, destMode, srcMode, n));
        }
        return outp;
    }

    static IEnumerable<(int, ushort)> Transfer(IMemory mem, uint sad, uint dad, int count, int unit, int destMode, int srcMode, int n)
    {
        var writes = new List<(int, ushort)>();
        for (int i = 0; i < count; i++)
        {
            uint s = srcMode switch { 2 => sad, 1 => sad - (uint)((n * count + i) * unit), _ => sad + (uint)((n * count + i) * unit) };
            int d = (int)(dad - Gba.Io) + (destMode == 2 ? 0 : destMode == 1 ? -i * unit : i * unit);
            try
            {
                if (unit == 4) { uint v = mem.U32(s); writes.Add((d, (ushort)v)); writes.Add((d + 2, (ushort)(v >> 16))); }
                else writes.Add((d, mem.U16(s)));
            }
            catch (Exception) { break; }   // a source the bridge can't read
        }
        return writes;
    }
}

/// <summary>The field as it was before the game started reworking the screen: the field
/// layers' scroll, the field's background palettes, and the sprite tiles on screen (the
/// field's own sprites; sprites added later are the game's, drawn over it).</summary>
public sealed class FieldReference
{
    public required ushort[] Scroll { get; init; }        // HOFS, VOFS of BG0-3
    public required ushort[] Palette { get; init; }       // the field's background colours
    public required IReadOnlySet<int> ObjTiles { get; init; }

    public static FieldReference Capture(IMemory mem, int fieldPalettes)
    {
        var scroll = new ushort[8];
        for (int bg = 0; bg < 4; bg++)
        {
            scroll[2 * bg] = mem.U16(Gba.Io + (uint)Gba.BgHofs(bg));
            scroll[2 * bg + 1] = mem.U16(Gba.Io + (uint)Gba.BgVofs(bg));
        }
        var pal = mem.Read(Gba.Palette, fieldPalettes * 32);
        var colors = new ushort[fieldPalettes * 16];
        for (int i = 0; i < colors.Length; i++) colors[i] = (ushort)(pal[2 * i] | pal[2 * i + 1] << 8);
        var oam = mem.Read(Gba.Oam, 0x400);
        var tiles = new HashSet<int>();
        for (int i = 0; i < 128; i++)
        {
            int a0 = oam[8 * i] | oam[8 * i + 1] << 8, a2 = oam[8 * i + 4] | oam[8 * i + 5] << 8;
            if ((a0 & 0x300) != 0x200) tiles.Add(a2 & 0x3FF);   // not hidden
        }
        return new FieldReference { Scroll = scroll, Palette = colors, ObjTiles = tiles };
    }
}

/// <summary>How the game's screen shows the field while the game reworks it, pixel by pixel
/// (Width × Height, row by row), for a client to redo over its own picture of the field.
/// <para><see cref="Field"/>, 4 floats a pixel: the screen position (x, y, in game pixels, can
/// lie off screen) of the untouched field picture this pixel shows; its brightness change
/// (-1 black … 0 … 1 white); and its weight in the pixel (0 = no field). A negative weight
/// means a mosaic block: show the field at that position flat, without the pixel's own offset
/// within it.</para>
/// <para><see cref="Overlay"/>, RGBA a pixel: what's drawn over or instead of the field. Alpha
/// 255: the game's own screen pixel, whole. Below that: the colour, at that weight (alpha
/// blending with the field).</para>
/// <para><see cref="FieldFade"/>: how far the field's palettes are faded, and to what.</para></summary>
public sealed record FieldComposite(int Width, int Height, float[] Field, byte[] Overlay, ScreenFade FieldFade)
{
    /// <summary>Whether the field shows at all.</summary>
    public bool FieldVisible
    {
        get
        {
            for (int i = 3; i < Field.Length; i += 4) if (Field[i] != 0) return true;
            return false;
        }
    }
}

public static class GbaCompositor
{
    const int Bd = 5, Obj = 4;   // layer bits in BLDCNT and the window masks: BG0-3, OBJ, backdrop

    /// <param name="fieldBgs">Bit mask of the backgrounds that are the field (bit n: BGn).</param>
    /// <param name="fieldPalettes">How many background palettes the field uses, from 0.</param>
    public static FieldComposite Compose(IMemory mem, ScanlineRegisters regs, FieldReference reference, int fieldBgs, int fieldPalettes)
    {
        const int W = Gba.Width, H = Gba.Height;
        var vram = mem.Read(Gba.Vram, 0x18000);
        var palRaw = mem.Read(Gba.Palette, 0x400);
        var pal = new ushort[0x200];
        for (int i = 0; i < pal.Length; i++) pal[i] = (ushort)(palRaw[2 * i] | palRaw[2 * i + 1] << 8);
        var objs = SpriteLayer(mem, vram, pal, reference, regs);

        var field = new float[W * H * 4];
        var overlay = new byte[W * H * 4];
        for (int y = 0; y < H; y++)
        {
            int dispcnt = regs[y, Gba.DISPCNT];
            bool forcedBlank = (dispcnt & 0x80) != 0;
            int mosaic = regs[y, Gba.MOSAIC];
            int mosW = (mosaic & 15) + 1, mosH = ((mosaic >> 4) & 15) + 1;
            var win0 = Window(regs[y, Gba.WIN0H], regs[y, Gba.WIN0V], y, (dispcnt & 0x2000) != 0);
            var win1 = Window(regs[y, Gba.WIN1H], regs[y, Gba.WIN1V], y, (dispcnt & 0x4000) != 0);
            bool windows = (dispcnt & 0xE000) != 0;
            int winIn = regs[y, Gba.WININ], winOut = regs[y, Gba.WINOUT];
            int bldcnt = regs[y, Gba.BLDCNT], bldMode = (bldcnt >> 6) & 3;
            int eva = Math.Min(regs[y, Gba.BLDALPHA] & 31, 16), evb = Math.Min((regs[y, Gba.BLDALPHA] >> 8) & 31, 16);
            int bldy = Math.Min(regs[y, Gba.BLDY] & 31, 16);
            // the field's top background, and where it's scrolled to against the reference
            int fieldBg = -1, fieldPrio = 99;
            for (int bg = 0; bg < 4; bg++)
            {
                if ((fieldBgs & (1 << bg)) == 0 || (dispcnt & (0x100 << bg)) == 0) continue;
                int p = regs[y, Gba.BgCnt(bg)] & 3;
                if (p < fieldPrio) (fieldBg, fieldPrio) = (bg, p);
            }
            int bg0cnt = regs[y, Gba.BG0CNT];
            bool bg0 = (fieldBgs & 1) == 0 && (dispcnt & 0x100) != 0;

            for (int x = 0; x < W; x++)
            {
                int i = y * W + x;
                if (forcedBlank) { GamePixel(overlay, i); continue; }
                int mask = !windows ? 0x3F
                    : win0(x) ? winIn & 0x3F
                    : win1(x) ? (winIn >> 8) & 0x3F
                    : winOut & 0x3F;   // (the OBJ window isn't modelled)
                // candidates: (sort key, layer bit, colour or -1 for the field)
                (int key, int layer, int color) top = (int.MaxValue, Bd, pal[0]), second = top;
                void Offer(int key, int layer, int color)
                {
                    if (key < top.key) { second = top; top = (key, layer, color); }
                    else if (key < second.key) second = (key, layer, color);
                }
                if (fieldBg >= 0 && (mask & (1 << fieldBg)) != 0) Offer(fieldPrio * 8 + 1 + fieldBg, fieldBg, -1);
                if (bg0 && (mask & 1) != 0 && Bg0Pixel(vram, pal, regs, y, x, bg0cnt, mosW, mosH) is int c0)
                    Offer((bg0cnt & 3) * 8 + 1, 0, c0);
                if ((dispcnt & 0x1000) != 0 && (mask & (1 << Obj)) != 0 && objs[i] is var (oc, op) && oc >= 0)
                    Offer(op * 8, Obj, oc);

                bool effects = !windows || (mask & 0x20) != 0;
                bool t1Top = (bldcnt & (1 << top.layer)) != 0, t2Second = (bldcnt & (0x100 << second.layer)) != 0;
                if (top.color < 0)
                {
                    // the field on top
                    var (sx, sy, flat) = FieldPos(regs, reference, y, x, fieldBg, mosW, mosH);
                    float bright = 0, weight = 1;
                    if (effects && t1Top && bldMode == 2) bright = bldy / 16f;
                    else if (effects && t1Top && bldMode == 3) bright = -bldy / 16f;
                    else if (effects && t1Top && bldMode == 1 && t2Second && second.color >= 0)
                    {
                        weight = eva / 16f;
                        SetOverlay(overlay, i, second.color, evb / 16f);
                    }
                    SetField(field, i, sx, sy, bright, flat ? -weight : weight);
                }
                else if (effects && bldMode == 1 && t1Top && t2Second && second.color < 0 && second.key != int.MaxValue)
                {
                    // something blended over the field
                    var (sx, sy, flat) = FieldPos(regs, reference, y, x, fieldBg, mosW, mosH);
                    SetField(field, i, sx, sy, 0, (flat ? -1 : 1) * evb / 16f);
                    SetOverlay(overlay, i, top.color, eva / 16f);
                }
                else GamePixel(overlay, i);
            }
        }
        return new FieldComposite(W, H, field, overlay, FieldFade(pal, reference, fieldPalettes));
    }

    static void GamePixel(byte[] overlay, int i) => overlay[4 * i + 3] = 255;

    static void SetOverlay(byte[] overlay, int i, int color, float weight)
    {
        var (r, g, b) = Gba.Rgb(color);
        overlay[4 * i] = r; overlay[4 * i + 1] = g; overlay[4 * i + 2] = b;
        overlay[4 * i + 3] = (byte)Math.Clamp((int)MathF.Round(weight * 254), 0, 254);
    }

    static void SetField(float[] field, int i, float sx, float sy, float bright, float weight)
    {
        field[4 * i] = sx; field[4 * i + 1] = sy; field[4 * i + 2] = bright; field[4 * i + 3] = weight;
    }

    /// <summary>Where on the untouched field picture a field pixel comes from: the scroll the
    /// game gives the line, against the reference; with mosaic, the block's centre.</summary>
    static (float x, float y, bool flat) FieldPos(ScanlineRegisters regs, FieldReference reference, int y, int x, int bg, int mosW, int mosH)
    {
        bool mosaic = (regs[y, Gba.BgCnt(bg)] & 0x40) != 0 && (mosW > 1 || mosH > 1);
        static int Delta(int now, int then) { int d = (now - then) & 0x1FF; return d >= 256 ? d - 512 : d; }
        int dx = Delta(regs[y, Gba.BgHofs(bg)], reference.Scroll[2 * bg]);
        int dy = Delta(regs[y, Gba.BgVofs(bg)], reference.Scroll[2 * bg + 1]);
        if (!mosaic) return (x + dx, y + dy, false);
        int mx = x - x % mosW, my = y - y % mosH;
        return (mx + mosW / 2f + dx, my + mosH / 2f + dy, true);
    }

    /// <summary>A window's test for x on line y, as mGBA draws it: X1..X2 and Y1..Y2 (end
    /// exclusive), clamped to the screen, wrapping around when the end comes before the start.</summary>
    static Func<int, bool> Window(int h, int v, int y, bool enabled)
    {
        if (!enabled) return _ => false;
        static (int start, int end) Clamp(int reg, int size)
        {
            int end = reg & 0xFF, start = reg >> 8;
            if (start > size && start > end) start = 0;
            if (end > size) { end = size; if (start > size) start = size; }
            return (start, end);
        }
        var (vs, ve) = Clamp(v, Gba.Height);
        bool inV = ve >= vs ? y >= vs && y < ve : !(y >= ve && y < vs);
        if (!inV) return _ => false;
        var (hs, he) = Clamp(h, Gba.Width);
        return he >= hs ? x => x >= hs && x < he : x => x < he || x >= hs;
    }

    /// <summary>BG0's colour at a screen pixel, or null where it's transparent: a text
    /// background (tile map entries of tile, flips and palette), 4 or 8 bits a pixel.</summary>
    static int? Bg0Pixel(byte[] vram, ushort[] pal, ScanlineRegisters regs, int y, int x, int cnt, int mosW, int mosH)
    {
        if ((cnt & 0x40) != 0) { x -= x % mosW; y -= y % mosH; }
        int px = (x + regs[y, Gba.BG0HOFS]) & 0x1FF, py = (y + regs[y, Gba.BG0VOFS]) & 0x1FF;
        int size = (cnt >> 14) & 3;
        int w = size is 1 or 3 ? 512 : 256, h = size is 2 or 3 ? 512 : 256;
        px &= w - 1; py &= h - 1;
        int screenBase = ((cnt >> 8) & 31) * 0x800, charBase = ((cnt >> 2) & 3) * 0x4000;
        // 32×32-tile screen blocks: right, then below
        int block = (px >> 8) + (w == 512 ? 2 : 1) * (py >> 8);
        int entryAt = screenBase + block * 0x800 + (((py & 255) >> 3) * 32 + ((px & 255) >> 3)) * 2;
        if (entryAt + 1 >= vram.Length) return null;
        int entry = vram[entryAt] | vram[entryAt + 1] << 8;
        int tx = px & 7, ty = py & 7;
        if ((entry & 0x400) != 0) tx = 7 - tx;
        if ((entry & 0x800) != 0) ty = 7 - ty;
        int tile = entry & 0x3FF;
        int index;
        if ((cnt & 0x80) != 0)
        {
            int at = charBase + tile * 64 + ty * 8 + tx;
            if (at >= 0x10000) return null;
            index = vram[at];
            return index == 0 ? null : pal[index];
        }
        int at4 = charBase + tile * 32 + ty * 4 + tx / 2;
        if (at4 >= 0x10000) return null;
        index = (vram[at4] >> ((tx & 1) * 4)) & 15;
        return index == 0 ? null : pal[((entry >> 12) & 15) * 16 + index];
    }

    static readonly (int w, int h)[,] ObjSizes =
    {
        { (8, 8), (16, 16), (32, 32), (64, 64) },
        { (16, 8), (32, 8), (32, 16), (64, 32) },
        { (8, 16), (8, 32), (16, 32), (32, 64) },
    };

    /// <summary>The sprites that aren't the field's (their tiles weren't on screen in the
    /// reference): each screen pixel's colour from the frontmost one there, and its priority;
    /// (-1, 0) where none is.</summary>
    static (int color, int prio)[] SpriteLayer(IMemory mem, byte[] vram, ushort[] pal, FieldReference reference, ScanlineRegisters regs)
    {
        var outp = new (int, int)[Gba.Width * Gba.Height];
        Array.Fill(outp, (-1, 0));
        var oam = mem.Read(Gba.Oam, 0x400);
        bool oneD = (regs[0, Gba.DISPCNT] & 0x40) != 0;
        int A(int i, int a) => oam[8 * i + 2 * a] | oam[8 * i + 2 * a + 1] << 8;
        // backwards, so the lower OAM index (in front) is drawn last
        for (int i = 127; i >= 0; i--)
        {
            int a0 = A(i, 0), a1 = A(i, 1), a2 = A(i, 2);
            bool affine = (a0 & 0x100) != 0;
            if (!affine && (a0 & 0x200) != 0) continue;   // hidden
            if (((a0 >> 10) & 3) == 2) continue;          // an OBJ window shape
            int shape = (a0 >> 14) & 3;
            if (shape == 3) continue;
            int tile = a2 & 0x3FF;
            if (reference.ObjTiles.Contains(tile)) continue;
            var (w, h) = ObjSizes[shape, (a1 >> 14) & 3];
            bool doubleSize = affine && (a0 & 0x200) != 0;
            int bw = doubleSize ? 2 * w : w, bh = doubleSize ? 2 * h : h;
            int sy0 = a0 & 0xFF, sx0 = a1 & 0x1FF;
            if (sy0 >= Gba.Height) sy0 -= 256;
            if (sx0 >= Gba.Width) sx0 -= 512;
            bool eight = (a0 & 0x2000) != 0;
            int prio = (a2 >> 10) & 3, palBank = (a2 >> 12) & 15;
            short pa = 256, pb = 0, pc = 0, pd = 256;
            if (affine)
            {
                int m = (a1 >> 9) & 31;
                short P(int k) => unchecked((short)(oam[32 * m + 8 * k + 6] | oam[32 * m + 8 * k + 7] << 8));
                (pa, pb, pc, pd) = (P(0), P(1), P(2), P(3));
            }
            bool hflip = !affine && (a1 & 0x1000) != 0, vflip = !affine && (a1 & 0x2000) != 0;
            for (int yy = 0; yy < bh; yy++)
            {
                int sy = sy0 + yy;
                if (sy < 0 || sy >= Gba.Height) continue;
                for (int xx = 0; xx < bw; xx++)
                {
                    int sx = sx0 + xx;
                    if (sx < 0 || sx >= Gba.Width) continue;
                    int tx, ty;
                    if (affine)
                    {
                        int cx = xx - bw / 2, cy = yy - bh / 2;
                        tx = ((pa * cx + pb * cy) >> 8) + w / 2;
                        ty = ((pc * cx + pd * cy) >> 8) + h / 2;
                        if (tx < 0 || ty < 0 || tx >= w || ty >= h) continue;
                    }
                    else { tx = hflip ? w - 1 - xx : xx; ty = vflip ? h - 1 - yy : yy; }
                    int tilesAcross = oneD ? w / 8 * (eight ? 2 : 1) : 32;
                    int t = tile + (ty / 8) * tilesAcross + (tx / 8) * (eight ? 2 : 1);
                    int idx;
                    if (eight)
                    {
                        int at = 0x10000 + (t & 0x3FF) * 32 + (ty & 7) * 8 + (tx & 7);
                        if (at >= vram.Length) continue;
                        idx = vram[at];
                        if (idx == 0) continue;
                        outp[sy * Gba.Width + sx] = (pal[0x100 + idx], prio);
                    }
                    else
                    {
                        int at = 0x10000 + (t & 0x3FF) * 32 + (ty & 7) * 4 + (tx & 7) / 2;
                        if (at >= vram.Length) continue;
                        idx = (vram[at] >> ((tx & 1) * 4)) & 15;
                        if (idx == 0) continue;
                        outp[sy * Gba.Width + sx] = (pal[0x100 + palBank * 16 + idx], prio);
                    }
                }
            }
        }
        return outp;
    }

    /// <summary>How far the field's background palettes have been faded since the reference,
    /// and to what colour: the fit of every colour c = r + a·(k − r) (a fade by a toward k, as
    /// the game's palette fades and blends do) over the colours that were there.</summary>
    public static ScreenFade FieldFade(ushort[] pal, FieldReference reference, int fieldPalettes)
    {
        // least squares in (a, a·kR, a·kG, a·kB): c − r = −a·r + a·k, per channel
        var m = new double[4, 5];
        int n = Math.Min(fieldPalettes * 16, reference.Palette.Length);
        for (int i = 0; i < n; i++)
        {
            int r = reference.Palette[i], c = pal[i];
            for (int ch = 0; ch < 3; ch++)
            {
                double rv = (r >> (5 * ch)) & 31, cv = (c >> (5 * ch)) & 31;
                var row = new double[4];
                row[0] = -rv; row[1 + ch] = 1;
                for (int p = 0; p < 4; p++)
                {
                    for (int q = 0; q < 4; q++) m[p, q] += row[p] * row[q];
                    m[p, 4] += row[p] * (cv - rv);
                }
            }
        }
        var sol = Solve(m);
        if (sol == null || sol[0] < 0.02) return default;
        double a = Math.Min(sol[0], 1);
        byte K(int ch) => (byte)Math.Clamp(sol[1 + ch] / sol[0] * 255 / 31, 0, 255);
        return new ScreenFade((float)a, K(0), K(1), K(2));
    }

    static double[]? Solve(double[,] m)
    {
        const int N = 4;
        for (int col = 0; col < N; col++)
        {
            int piv = col;
            for (int r = col + 1; r < N; r++) if (Math.Abs(m[r, col]) > Math.Abs(m[piv, col])) piv = r;
            if (Math.Abs(m[piv, col]) < 1e-9) return null;
            for (int c = 0; c <= N; c++) (m[col, c], m[piv, c]) = (m[piv, c], m[col, c]);
            for (int r = 0; r < N; r++)
            {
                if (r == col) continue;
                double f = m[r, col] / m[col, col];
                for (int c = col; c <= N; c++) m[r, c] -= f * m[col, c];
            }
        }
        var x = new double[N];
        for (int i = 0; i < N; i++) x[i] = m[i, N] / m[i, i];
        return x;
    }
}
