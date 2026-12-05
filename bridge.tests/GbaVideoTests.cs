// The GBA screen model (GbaVideo.cs) on hand-made video states, one per kind of trick the
// battle transitions play on the field: scrolling lines, windows, BG0 graphics, new sprites,
// brightness, mosaic, alpha blending and palette fades.
using System;
using System.Collections.Generic;
using Emerald.Bridge;
using Xunit;

namespace Emerald.Bridge.Tests;

public class GbaVideoTests
{
    /// <summary>I/O, palette, VRAM, OAM and some EWRAM, set up as the field: the map on BG1-3
    /// (priorities 1-3), BG0 on top and empty, a field palette, the field's sprite (tile 0).</summary>
    sealed class Video : IMemory
    {
        public readonly byte[] Io = new byte[0x400], Pal = new byte[0x400], Vram = new byte[0x18000], Oam = new byte[0x400], Ewram = new byte[0x1000];

        public Video()
        {
            Reg(Gba.DISPCNT, 0x1F40);
            for (int bg = 0; bg < 4; bg++) { Reg(Gba.BgCnt(bg), bg | (bg == 0 ? 31 << 8 : 0)); Reg(Gba.BgHofs(bg), bg == 0 ? 0 : 8); }
            for (int i = 1; i < 13 * 16; i++) Color(i, (i * 7 % 31) | (i * 11 % 31) << 5 | (i * 5 % 31) << 10);
            for (int i = 0; i < 128; i++) W16(Oam, 8 * i, 0x200);
            Sprite(0, 64, 100, tile: 0);
        }

        public void Reg(int reg, int v) => W16(Io, reg, v);
        public void Color(int i, int c) => W16(Pal, 2 * i, c);
        public void Sprite(int slot, int y, int x, int tile, int prio = 0) { W16(Oam, 8 * slot, y); W16(Oam, 8 * slot + 2, x); W16(Oam, 8 * slot + 4, tile | prio << 10); }
        public static void W16(byte[] b, int at, int v) { b[at] = (byte)v; b[at + 1] = (byte)(v >> 8); }

        (byte[], int) Loc(uint a) => (a >> 24) switch
        {
            0x02 => (Ewram, (int)(a - 0x02000000)),
            0x04 => (Io, (int)(a - Gba.Io)),
            0x05 => (Pal, (int)(a - Gba.Palette)),
            0x06 => (Vram, (int)(a - Gba.Vram)),
            0x07 => (Oam, (int)(a - Gba.Oam)),
            _ => throw new ArgumentOutOfRangeException(nameof(a)),
        };
        public byte U8(uint a) { var (b, o) = Loc(a); return b[o]; }
        public ushort U16(uint a) { var (b, o) = Loc(a); return (ushort)(b[o] | b[o + 1] << 8); }
        public uint U32(uint a) => (uint)(U16(a) | U16(a + 2) << 16);
        public byte[] Read(uint a, int n) { var (b, o) = Loc(a); return b.AsSpan(o, n).ToArray(); }
    }

    static FieldComposite Compose(Video v, FieldReference reference, Func<int, IEnumerable<(int, ushort)>>? hblank = null) =>
        GbaCompositor.Compose(v, ScanlineRegisters.Read(v, hblank), reference, 0b1110, 13);

    static (float x, float y, float bright, float weight) F(FieldComposite c, int x, int y)
    {
        int i = (y * 240 + x) * 4;
        return (c.Field[i], c.Field[i + 1], c.Field[i + 2], c.Field[i + 3]);
    }

    static int OverlayAlpha(FieldComposite c, int x, int y) => c.Overlay[(y * 240 + x) * 4 + 3];

    [Fact]
    public void UntouchedFieldIsAllField()
    {
        var v = new Video();
        var c = Compose(v, FieldReference.Capture(v, 13));
        Assert.Equal((10f, 20f, 0f, 1f), F(c, 10, 20));
        Assert.Equal(0, OverlayAlpha(c, 10, 20));
        Assert.Equal(default, c.FieldFade);
    }

    [Fact]
    public void LinesScrolledByTheHBlankHandlerMoveTheField()
    {
        // Ripple/Shuffle: BG1-3's vertical scroll per line; Swirl/Wave: horizontal
        var v = new Video();
        var r = FieldReference.Capture(v, 13);
        var c = Compose(v, r, line => new (int, ushort)[] { (Gba.BgVofs(1), (ushort)(line % 3)), (Gba.BgHofs(1), (ushort)(8 - line % 5)) });
        Assert.Equal((50f - 6 % 5, 7f + 6 % 3), (F(c, 50, 7).x, F(c, 50, 7).y));   // line 7 got line 6's writes
    }

    [Fact]
    public void HBlankDmaIntoAWindowWipesTheField()
    {
        // ClockwiseWipe/AngledWipes/Blackhole: WIN0H per line by DMA, the field inside only;
        // a window whose end comes before its start wraps around
        var v = new Video();
        var r = FieldReference.Capture(v, 13);
        v.Reg(Gba.DISPCNT, 0x1F40 | 0x2000);
        v.Reg(Gba.WININ, 0x3F); v.Reg(Gba.WINOUT, 0); v.Reg(Gba.WIN0V, 160);
        for (int i = 0; i < 160; i++) Video.W16(v.Ewram, 2 * i, i < 80 ? 100 << 8 | 200 : 200 << 8 | 40);
        uint dma = Gba.Io + Gba.DMA0SAD;
        Video.W16(v.Io, Gba.DMA0SAD, 0); Video.W16(v.Io, Gba.DMA0SAD + 2, 0x0200);   // 0x02000000
        Video.W16(v.Io, Gba.DMA0SAD + 4, Gba.WIN0H); Video.W16(v.Io, Gba.DMA0SAD + 6, 0x0400);
        Video.W16(v.Io, Gba.DMA0SAD + 8, 1); Video.W16(v.Io, Gba.DMA0SAD + 10, 0xA240);
        var c = Compose(v, r);
        Assert.Equal(1f, F(c, 150, 10).weight);
        Assert.Equal(0f, F(c, 99, 10).weight);
        Assert.Equal(255, OverlayAlpha(c, 99, 10));
        Assert.Equal(0f, F(c, 200, 10).weight);
        Assert.Equal(1f, F(c, 20, 120).weight);                       // wrapped: [0, 40) and [200, 240)
        Assert.Equal(1f, F(c, 210, 120).weight);
        Assert.Equal(0f, F(c, 100, 120).weight);
    }

    [Fact]
    public void Bg0GraphicsCoverTheField()
    {
        // BigPokeball, GridSquares, Mugshots' banners, the legendary and Frontier patterns: tiles on BG0
        var v = new Video();
        var r = FieldReference.Capture(v, 13);
        for (int p = 0; p < 32; p++) v.Vram[1 * 32 + p] = 0x11;      // tile 1: every pixel colour 1
        Video.W16(v.Vram, 31 * 0x800 + (2 * 32 + 3) * 2, 1 | 14 << 12);   // map (3, 2): tile 1, palette 14
        v.Color(14 * 16 + 1, 0x7FFF);
        var c = Compose(v, r);
        Assert.Equal(255, OverlayAlpha(c, 3 * 8 + 4, 2 * 8 + 4));
        Assert.Equal(0f, F(c, 3 * 8 + 4, 2 * 8 + 4).weight);
        Assert.Equal(1f, F(c, 2 * 8 + 4, 2 * 8 + 4).weight);
    }

    [Fact]
    public void NewSpritesCoverTheFieldButTheFieldsOwnDont()
    {
        // PokeballsTrail's balls, Mugshots' trainer and player: sprites the field didn't have
        var v = new Video();
        for (int p = 0; p < 32; p++) { v.Vram[0x10000 + p] = 0x11; v.Vram[0x10000 + 5 * 32 + p] = 0x22; }
        var r = FieldReference.Capture(v, 13);
        v.Sprite(1, 20, 30, tile: 5);
        var c = Compose(v, r);
        Assert.Equal(255, OverlayAlpha(c, 33, 23));                   // the new 8×8 sprite
        Assert.Equal(1f, F(c, 103, 67).weight);                       // the field's own
    }

    [Fact]
    public void BrightnessPerLineBrightensTheField()
    {
        // WhiteBarsFade: BLDCNT brighten on BG1-3, BLDY per line from the HBlank handler
        var v = new Video();
        var r = FieldReference.Capture(v, 13);
        v.Reg(Gba.BLDCNT, 0b1110 | 2 << 6);
        var c = Compose(v, r, line => new (int, ushort)[] { (Gba.BLDY, (ushort)(line < 50 ? 8 : 16)) });
        Assert.Equal(0.5f, F(c, 10, 20).bright);
        Assert.Equal(1f, F(c, 10, 100).bright);
        v.Reg(Gba.BLDCNT, 0b1110 | 3 << 6); v.Reg(Gba.BLDY, 4);
        Assert.Equal(-0.25f, F(Compose(v, r), 10, 20).bright);
    }

    [Fact]
    public void MosaicShowsTheFieldInFlatBlocks()
    {
        // Blur: MOSAIC with the mosaic bit on BG1-3
        var v = new Video();
        var r = FieldReference.Capture(v, 13);
        v.Reg(Gba.MOSAIC, 3 | 3 << 4);                                // 4×4 blocks
        for (int bg = 1; bg < 4; bg++) v.Reg(Gba.BgCnt(bg), bg | 0x40);
        var c = Compose(v, r);
        Assert.Equal((2f, 2f, 0f, -1f), F(c, 1, 3));
        Assert.Equal((6f, 2f, 0f, -1f), F(c, 7, 0));
    }

    [Fact]
    public void AlphaBlendedBg0MixesWithTheField()
    {
        // FrontierLogoWave: the logo on BG0 blended over the field
        var v = new Video();
        var r = FieldReference.Capture(v, 13);
        for (int p = 0; p < 32; p++) v.Vram[1 * 32 + p] = 0x11;
        Video.W16(v.Vram, 31 * 0x800, 1 | 14 << 12);
        v.Color(14 * 16 + 1, 0x001F);
        v.Reg(Gba.BLDCNT, 1 | 1 << 6 | 0b1110 << 8);
        v.Reg(Gba.BLDALPHA, 8 | 12 << 8);
        var c = Compose(v, r);
        Assert.Equal(0.75f, F(c, 3, 3).weight);
        Assert.Equal(127, OverlayAlpha(c, 3, 3));
        Assert.Equal(255, c.Overlay[(3 * 240 + 3) * 4]);
    }

    [Fact]
    public void PaletteFadesAreMeasuredAgainstTheReference()
    {
        // the palette fades and blends the transitions run (FadeScreenBlack, BlendPalettes…)
        var v = new Video();
        var r = FieldReference.Capture(v, 13);
        for (int i = 0; i < 13 * 16; i++)
        {
            int c = r.Palette[i];
            int Ch(int s) { int x = (c >> s) & 31; return (x + 31) / 2; }   // halfway to white
            v.Color(i, Ch(0) | Ch(5) << 5 | Ch(10) << 10);
        }
        var fade = Compose(v, r).FieldFade;
        Assert.InRange(fade.Amount, 0.45f, 0.55f);
        Assert.True(fade.R > 240 && fade.G > 240 && fade.B > 240);
    }
}
