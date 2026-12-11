// In-process mGBA core over native/libgba3d.so (its emulator half, host/gbahost.c), stepped
// one frame at a time. Memory regions are read straight from mGBA's own buffers.
using System;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;

namespace Emerald.Bridge;

public static class Keys
{
    public const uint A = 1 << 0, B = 1 << 1, Select = 1 << 2, Start = 1 << 3;
    public const uint Right = 1 << 4, Left = 1 << 5, Up = 1 << 6, Down = 1 << 7;
    public const uint R = 1 << 8, L = 1 << 9;
}

/// <summary>Read access to the GBA bus (only the regions the bridge needs).</summary>
public interface IMemory
{
    byte U8(uint address);
    ushort U16(uint address);
    uint U32(uint address);
    short S16(uint address) => unchecked((short)U16(address));
    byte[] Read(uint address, int length);
}

/// <summary>What the host loop needs from an emulator (real or fake).</summary>
public interface ICore : IMemory, IDisposable
{
    void SetKeys(uint keys);
    void RunFrame();
    uint Frame { get; }
    /// <summary>Last frame as 240x160 RGBA8 (alpha 255), or null if unavailable.</summary>
    byte[]? VideoRgba();
    byte[]? SaveState() => null;
    void LoadState(byte[] state) => throw new NotSupportedException();
}

public class CoreException(string message) : Exception(message);

internal static partial class Native
{
    public const string Lib = "gba3d";
    const string File_ = "libgba3d.so";

    static Native() => NativeLibrary.SetDllImportResolver(typeof(Native).Assembly, Resolve);

    static IntPtr Resolve(string name, Assembly asm, DllImportSearchPath? path)
    {
        if (name != Lib) return IntPtr.Zero;
        foreach (var candidate in Candidates())
            if (File.Exists(candidate) && NativeLibrary.TryLoad(candidate, out var h))
                return h;
        throw new CoreException($"{File_} not found; build it with `make native` (needs libmgba-dev and a " +
                                "C++20 compiler) or set GBA3D_LIB");
    }

    static System.Collections.Generic.IEnumerable<string> Candidates()
    {
        var env = Environment.GetEnvironmentVariable("GBA3D_LIB");
        if (!string.IsNullOrEmpty(env)) yield return env;
        foreach (var start in new[] { AppContext.BaseDirectory, Directory.GetCurrentDirectory() })
        {
            yield return Path.Combine(start, File_);
            for (var dir = new DirectoryInfo(start); dir != null; dir = dir.Parent)
                yield return Path.Combine(dir.FullName, "native", File_);
        }
    }

    [DllImport(Lib)] public static extern IntPtr gh_open([MarshalAs(UnmanagedType.LPUTF8Str)] string rom,
                                                         [MarshalAs(UnmanagedType.LPUTF8Str)] string? save);
    [DllImport(Lib)] public static extern void gh_close(IntPtr h);
    [DllImport(Lib)] public static extern void gh_set_keys(IntPtr h, uint keys);
    [DllImport(Lib)] public static extern void gh_run_frame(IntPtr h);
    [DllImport(Lib)] public static extern uint gh_frame(IntPtr h);
    [DllImport(Lib)] public static extern IntPtr gh_video(IntPtr h, out uint width, out uint height);
    [DllImport(Lib)] public static extern int gh_color_bits();
    [DllImport(Lib)] public static extern IntPtr gh_block(IntPtr h, [MarshalAs(UnmanagedType.LPUTF8Str)] string name,
                                                          out nuint size, out uint start);
    [DllImport(Lib)] public static extern IntPtr gh_io(IntPtr h, out nuint size);
    [DllImport(Lib)] public static extern nuint gh_state_size(IntPtr h);
    [DllImport(Lib)] public static extern int gh_save_state(IntPtr h, byte[] buffer);
    [DllImport(Lib)] public static extern int gh_load_state(IntPtr h, byte[] buffer);
}

public sealed unsafe class GbaCore : ICore
{
    readonly record struct Block(IntPtr Ptr, int Size, uint Start);

    IntPtr _h;
    readonly Block _ewram, _iwram, _rom, _io, _palette, _vram, _oam;
    readonly IntPtr _video;
    readonly int _videoStride;

    public GbaCore(string rom, string? save = null)
    {
        if (Native.gh_color_bits() != 32) throw new CoreException("libmgba must be built with 32-bit color");
        _h = Native.gh_open(rom, save);
        if (_h == IntPtr.Zero) throw new CoreException($"could not load {rom}");
        _ewram = Map("wram");
        _iwram = Map("iwram");
        _rom = Map("cart0");
        var io = Native.gh_io(_h, out var ioSize);   // the I/O registers as last written
        if (io == IntPtr.Zero) throw new CoreException("I/O registers not available");
        _io = new Block(io, (int)ioSize, 0x04000000);
        _palette = Map("palette");
        _vram = Map("vram");
        _oam = Map("oam");
        _video = Native.gh_video(_h, out var w, out _);
        _videoStride = (int)w;
        NativeMemory = new MemoryHandle(Native.Check(Native.br_memory_mgba(_h)));
    }

    /// <summary>The same memory for the native bridge.</summary>
    internal MemoryHandle NativeMemory { get; }

    Block Map(string name)
    {
        var p = Native.gh_block(_h, name, out var size, out var start);
        if (p == IntPtr.Zero) throw new CoreException($"memory block {name} not available");
        return new Block(p, (int)size, start);
    }

    byte* Ptr(uint address, int length)
    {
        Block b = (address >> 24) switch
        {
            0x02 => _ewram,
            0x03 => _iwram,
            0x04 => _io,
            0x05 => _palette,
            0x06 => _vram,
            0x07 => _oam,
            >= 0x08 and < 0x0E => _rom,
            _ => throw new CoreException($"address {address:x8} is not in a readable region"),
        };
        var off = (int)((address - b.Start) % (uint)b.Size);   // folds mirrors (ROM wait states, WRAM)
        if (off + length > b.Size) throw new CoreException($"read past end of region at {address:x8}");
        return (byte*)b.Ptr + off;
    }

    public byte U8(uint a) => *Ptr(a, 1);
    public ushort U16(uint a) { var p = Ptr(a, 2); return (ushort)(p[0] | p[1] << 8); }
    public uint U32(uint a) { var p = Ptr(a, 4); return (uint)(p[0] | p[1] << 8 | p[2] << 16 | p[3] << 24); }
    public byte[] Read(uint a, int n) => new ReadOnlySpan<byte>(Ptr(a, n), n).ToArray();

    public void SetKeys(uint keys) => Native.gh_set_keys(_h, keys);
    public void RunFrame() => Native.gh_run_frame(_h);
    public uint Frame => Native.gh_frame(_h);

    public byte[]? VideoRgba()
    {
        var src = (byte*)_video;
        var dst = new byte[240 * 160 * 4];
        for (int y = 0; y < 160; y++)
        for (int x = 0; x < 240; x++)
        {
            int s = (y * _videoStride + x) * 4, d = (y * 240 + x) * 4;
            dst[d] = src[s]; dst[d + 1] = src[s + 1]; dst[d + 2] = src[s + 2]; dst[d + 3] = 255;
        }
        return dst;
    }

    public byte[]? SaveState()
    {
        var buf = new byte[(int)Native.gh_state_size(_h)];
        if (Native.gh_save_state(_h, buf) == 0) throw new CoreException("saveState failed");
        return buf;
    }

    public void LoadState(byte[] state)
    {
        if (Native.gh_load_state(_h, state) == 0) throw new CoreException("loadState failed");
    }

    public void Dispose()
    {
        NativeMemory.Dispose();
        if (_h != IntPtr.Zero) { Native.gh_close(_h); _h = IntPtr.Zero; }
    }
}
