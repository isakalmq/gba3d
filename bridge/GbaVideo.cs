// The GBA's picture, worked out from its video state (I/O registers line by line, VRAM, OAM,
// palette RAM), to tell a client how the game's screen shows the field while the game reworks
// it (a battle transition): where each screen pixel's field picture comes from, how bright it
// is, and where something else covers it. Nothing here knows which game runs; the game layer
// says which layers are the field and what its HBlank interrupt writes.
// The work happens in the native bridge (native/src/gba_video.cpp).
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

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
    internal const int Regs = 0x30;   // halfwords a line keeps (the video registers 0x00-0x5F)
    internal readonly ushort[] Lines = new ushort[Gba.Height * Regs];

    public ushort this[int line, int reg] => Lines[line * Regs + (reg >> 1)];

    /// <param name="hblankWrites">What the game's HBlank interrupt writes after a line is drawn
    /// (register offset, value), for the next line; null if it has no HBlank handler.</param>
    public static ScanlineRegisters Read(IMemory mem, Func<int, IEnumerable<(int Reg, ushort Value)>>? hblankWrites = null)
    {
        var writes = new List<HBlankWrite>();
        if (hblankWrites != null)
            for (int line = 0; line < Gba.Height - 1; line++)
                foreach (var (reg, value) in hblankWrites(line)) writes.Add(new HBlankWrite { Line = line, Reg = reg, Value = value });
        var regs = new ScanlineRegisters();
        var w = writes.ToArray();
        CallbackMemory.Use(mem, m =>
            Native.br_scanlines_read(m, w, (nuint)w.Length, regs.Lines) != 0 ? 0 : throw new BridgeException(Native.LastError));
        return regs;
    }
}

[StructLayout(LayoutKind.Sequential)]
internal struct HBlankWrite
{
    public int Line, Reg;
    public ushort Value, Pad;
}

[StructLayout(LayoutKind.Sequential)]
internal struct RawFade
{
    public float Amount;
    public byte R, G, B, Pad;

    public ScreenFade ToFade() => new(Amount, R, G, B);
}

/// <summary>The field as it was before the game started reworking the screen: the field
/// layers' scroll, the field's background palettes, and the sprite tiles on screen (the
/// field's own sprites; sprites added later are the game's, drawn over it).</summary>
public sealed class FieldReference
{
    public required ushort[] Scroll { get; init; }        // HOFS, VOFS of BG0-3
    public required ushort[] Palette { get; init; }       // the field's background colours
    public required IReadOnlySet<int> ObjTiles { get; init; }

    FieldReferenceHandle? _handle;

    /// <summary>The same reference in the native bridge.</summary>
    internal FieldReferenceHandle Handle
    {
        get
        {
            if (_handle != null) return _handle;
            var tiles = new int[ObjTiles.Count];
            int i = 0;
            foreach (var t in ObjTiles) tiles[i++] = t;
            return _handle = new FieldReferenceHandle(Native.Check(Native.br_field_reference_new(
                Scroll, Palette, (nuint)Palette.Length, tiles, (nuint)tiles.Length)));
        }
    }

    internal static unsafe FieldReference FromNative(FieldReferenceHandle h)
    {
        var scroll = new ushort[8];
        Native.br_field_reference_get(h, scroll, out var pal, out var palLen, out var tiles, out var tilesLen);
        return new FieldReference
        {
            Scroll = scroll,
            Palette = new ReadOnlySpan<ushort>((void*)pal, (int)palLen).ToArray(),
            ObjTiles = new HashSet<int>(new ReadOnlySpan<int>((void*)tiles, (int)tilesLen).ToArray()),
            _handle = h,
        };
    }

    public static FieldReference Capture(IMemory mem, int fieldPalettes) =>
        FromNative(new FieldReferenceHandle(CallbackMemory.Use(mem, m =>
            Native.Check(Native.br_field_reference_capture(m, fieldPalettes)))));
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
    /// <param name="fieldBgs">Bit mask of the backgrounds that are the field (bit n: BGn).</param>
    /// <param name="fieldPalettes">How many background palettes the field uses, from 0.</param>
    public static FieldComposite Compose(IMemory mem, ScanlineRegisters regs, FieldReference reference, int fieldBgs, int fieldPalettes)
    {
        const int W = Gba.Width, H = Gba.Height;
        var field = new float[W * H * 4];
        var overlay = new byte[W * H * 4];
        var fade = CallbackMemory.Use(mem, m =>
            Native.br_compose(m, regs.Lines, reference.Handle, fieldBgs, fieldPalettes, field, overlay, out var f) != 0
                ? f : throw new BridgeException(Native.LastError));
        return new FieldComposite(W, H, field, overlay, fade.ToFade());
    }

    /// <summary>How far the field's background palettes have been faded since the reference,
    /// and to what colour: the fit of every colour c = r + a·(k − r) (a fade by a toward k, as
    /// the game's palette fades and blends do) over the colours that were there.</summary>
    public static ScreenFade FieldFade(ushort[] pal, FieldReference reference, int fieldPalettes)
    {
        Native.br_field_fade(pal, (nuint)pal.Length, reference.Handle, fieldPalettes, out var f);
        return f.ToFade();
    }
}
