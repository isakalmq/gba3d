// P/Invoke over the C++ bridge's C API (native/capi/gba3d.h), in native/libgba3d.so beside
// the emulator. The C# types keep their shape; the work happens in C++.
using System;
using System.Runtime.ExceptionServices;
using System.Runtime.InteropServices;

namespace Emerald.Bridge;

/// <summary>A failure the native bridge reported (br_last_error).</summary>
public class BridgeException(string message) : Exception(message);

internal static partial class Native
{
    [DllImport(Lib)] static extern IntPtr br_last_error();
    [DllImport(Lib)] public static extern void br_free(IntPtr p);

    [DllImport(Lib)] public static extern IntPtr br_data_new(byte[] json, nuint len);
    [DllImport(Lib)] public static extern void br_data_free(IntPtr d);

    [DllImport(Lib)] public static extern IntPtr br_text_decode(DataHandle d, byte[] bytes, nuint len, long stop);

    // memory
    [DllImport(Lib)] public static extern IntPtr br_memory_mgba(IntPtr gh);
    [DllImport(Lib)] public static extern unsafe IntPtr br_memory_callbacks(CoreCallbacks* cb);
    [DllImport(Lib)] public static extern void br_memory_free(IntPtr m);

    // map grid
    [DllImport(Lib)] public static extern IntPtr br_grid_new(DataHandle d, ushort[] blocks, byte[] behaviors, int width,
                                                             int height, int connections, uint primaryTileset, ushort[]? border);
    [DllImport(Lib)] public static extern void br_grid_free(IntPtr g);
    [DllImport(Lib)] public static extern void br_grid_info(GridHandle g, out int width, out int height, out int connections,
                                                            out uint primaryTileset, [Out] ushort[] border4);
    [DllImport(Lib)] public static extern IntPtr br_grid_blocks(GridHandle g);
    [DllImport(Lib)] public static extern IntPtr br_grid_behaviors(GridHandle g);
    [DllImport(Lib)] public static extern int br_grid_collision(GridHandle g, int bx, int by);
    [DllImport(Lib)] public static extern int br_grid_elevation(GridHandle g, int bx, int by);
    [DllImport(Lib)] public static extern int br_grid_behavior(GridHandle g, int bx, int by);
    [DllImport(Lib)] public static extern int br_grid_metatile(GridHandle g, int bx, int by);
    [DllImport(Lib)] public static extern int br_grid_drawn_metatile(GridHandle g, int bx, int by);
    [DllImport(Lib)] public static extern int br_grid_defined(GridHandle g, int bx, int by);
    [DllImport(Lib)] public static extern IntPtr br_grid_reader_new(DataHandle d);
    [DllImport(Lib)] public static extern void br_grid_reader_free(IntPtr r);
    [DllImport(Lib)] public static extern IntPtr br_grid_read(GridReaderHandle r, MemoryHandle m);

    // map features
    [DllImport(Lib)] public static extern IntPtr br_features_find(GridHandle g, int margin, out nuint count);
    [DllImport(Lib)] public static extern IntPtr br_ledges_find(GridHandle g, out nuint count);
    [DllImport(Lib)] public static extern int br_feature_is_tree_tile(GridHandle g, int x, int y);
    [DllImport(Lib)] public static extern int br_feature_is_flower_tile(GridHandle g, int x, int y);
    [DllImport(Lib)] public static extern int br_feature_is_sign_tile(GridHandle g, int x, int y);
    [DllImport(Lib)] public static extern int br_feature_is_plain_grass(GridHandle g, int x, int y);
    [DllImport(Lib)] public static extern int br_feature_is_grass(DataHandle d, int behavior);
    [DllImport(Lib)] public static extern int br_feature_is_building(int kind);
    [DllImport(Lib)] public static extern void br_feature_block_size(int kind, out int width, out int height);
    [DllImport(Lib)] public static extern nuint br_building_count();
    [DllImport(Lib)] public static extern int br_building(nuint i, out int kind, out int width, out int height,
                                                          out int mirrored, out IntPtr cells);
    [DllImport(Lib)] public static extern int br_ledge_ccw(int dir);
    [DllImport(Lib)] public static extern nuint br_ledge_ports(int shape, int facing, [Out] int[] out4);

    // GBA video
    [DllImport(Lib)] public static extern int br_scanlines_read(MemoryHandle m, HBlankWrite[] writes, nuint n, [Out] ushort[] lines);
    [DllImport(Lib)] public static extern IntPtr br_field_reference_capture(MemoryHandle m, int fieldPalettes);
    [DllImport(Lib)] public static extern IntPtr br_field_reference_new(ushort[] scroll8, ushort[] palette, nuint paletteLen,
                                                                        int[] objTiles, nuint objTilesLen);
    [DllImport(Lib)] public static extern void br_field_reference_free(IntPtr r);
    [DllImport(Lib)] public static extern void br_field_reference_get(FieldReferenceHandle r, [Out] ushort[] scroll8,
                                                                      out IntPtr palette, out nuint paletteLen,
                                                                      out IntPtr objTiles, out nuint objTilesLen);
    [DllImport(Lib)] public static extern int br_compose(MemoryHandle m, ushort[] lines, FieldReferenceHandle r, int fieldBgs,
                                                         int fieldPalettes, [Out] float[] field, [Out] byte[] overlay,
                                                         out RawFade fade);
    [DllImport(Lib)] public static extern void br_field_fade(ushort[] palette, nuint len, FieldReferenceHandle r,
                                                             int fieldPalettes, out RawFade fade);

    // snapshots
    [DllImport(Lib)] public static extern IntPtr br_snapshot_read(DataHandle d, MemoryHandle m, uint frame, IntPtr prev);
    [DllImport(Lib)] public static extern void br_snapshot_free(IntPtr s);
    [DllImport(Lib)] public static extern IntPtr br_snapshot_json(SnapshotHandle s);
    [DllImport(Lib)] public static extern int br_snapshot_composite(SnapshotHandle s, out IntPtr field, out IntPtr overlay,
                                                                    out RawFade fade);
    [DllImport(Lib)] public static extern int br_frame_finished(DataHandle d, MemoryHandle m);
    [DllImport(Lib)] public static extern int br_dialogue_frame_shown(DataHandle d, MemoryHandle m);
    [DllImport(Lib)] public static extern IntPtr br_text_box([MarshalAs(UnmanagedType.LPUTF8Str)] string shown, int waiting,
                                                             int lines);

    // the host loop
    [DllImport(Lib)] public static extern IntPtr br_host_new(DataHandle d, MemoryHandle core, int checkRom);
    [DllImport(Lib)] public static extern void br_host_free(IntPtr h);
    [DllImport(Lib)] public static extern int br_host_submit(HostHandle h, int id, ref IntentArgs args, int replace);
    [DllImport(Lib)] public static extern void br_host_cancel(HostHandle h, [MarshalAs(UnmanagedType.LPUTF8Str)] string reason);
    [DllImport(Lib)] public static extern int br_host_busy(HostHandle h);
    [DllImport(Lib)] public static extern int br_host_current(HostHandle h, out int id);
    [DllImport(Lib)] public static extern void br_host_set_raw_keys(HostHandle h, uint keys);
    [DllImport(Lib)] public static extern uint br_host_raw_keys(HostHandle h);
    [DllImport(Lib)] public static extern IntPtr br_host_step(HostHandle h, int hasRaw, uint raw);
    [DllImport(Lib)] public static extern IntPtr br_host_take_updates(HostHandle h);
    [DllImport(Lib)] public static extern int br_host_reset(HostHandle h, [MarshalAs(UnmanagedType.LPUTF8Str)] string reason);
    [DllImport(Lib)] public static extern IntPtr br_host_snapshot(HostHandle h);
    [DllImport(Lib)] public static extern IntPtr br_host_grid(HostHandle h);
    [DllImport(Lib)] public static extern int br_host_grid_version(HostHandle h);
    [DllImport(Lib)] public static extern IntPtr br_events_diff(IntPtr prev, SnapshotHandle cur);

    public static string LastError => Marshal.PtrToStringUTF8(br_last_error()) ?? "";

    /// <summary>p, or a BridgeException with the native error if it is null.</summary>
    public static IntPtr Check(IntPtr p) => p != IntPtr.Zero ? p : throw new BridgeException(LastError);

    /// <summary>p, which may be null for "nothing" (no error set), or a BridgeException.</summary>
    public static IntPtr CheckOrNull(IntPtr p)
    {
        if (p != IntPtr.Zero) return p;
        var e = LastError;
        return e.Length == 0 ? IntPtr.Zero : throw new BridgeException(e);
    }

    /// <summary>The bytes of a UTF-8 string the library returned, released.</summary>
    public static unsafe byte[] TakeBytes(IntPtr p)
    {
        Check(p);
        try { return MemoryMarshal.CreateReadOnlySpanFromNullTerminated((byte*)p).ToArray(); }
        finally { br_free(p); }
    }

    /// <summary>A UTF-8 string the library returned, released.</summary>
    public static string TakeString(IntPtr p)
    {
        Check(p);
        try { return Marshal.PtrToStringUTF8(p) ?? ""; }
        finally { br_free(p); }
    }
}

internal sealed class DataHandle : SafeHandle
{
    public DataHandle() : base(IntPtr.Zero, true) { }
    public DataHandle(IntPtr h) : base(IntPtr.Zero, true) => SetHandle(h);
    public override bool IsInvalid => handle == IntPtr.Zero;
    protected override bool ReleaseHandle() { Native.br_data_free(handle); return true; }
}

internal abstract class NativeHandle(Action<IntPtr> free) : SafeHandle(IntPtr.Zero, true)
{
    public override bool IsInvalid => handle == IntPtr.Zero;
    protected override bool ReleaseHandle() { free(handle); return true; }
    public void Set(IntPtr h) => SetHandle(h);
}

internal sealed class MemoryHandle : NativeHandle
{
    public MemoryHandle() : base(Native.br_memory_free) { }
    public MemoryHandle(IntPtr h) : this() => Set(h);
}

internal sealed class GridHandle : NativeHandle
{
    public GridHandle() : base(Native.br_grid_free) { }
    public GridHandle(IntPtr h) : this() => Set(h);
}

internal sealed class FieldReferenceHandle : NativeHandle
{
    public FieldReferenceHandle() : base(Native.br_field_reference_free) { }
    public FieldReferenceHandle(IntPtr h) : this() => Set(h);
}

internal sealed class SnapshotHandle : NativeHandle
{
    public SnapshotHandle() : base(Native.br_snapshot_free) { }
    public SnapshotHandle(IntPtr h) : this() => Set(h);
}

internal sealed class HostHandle : NativeHandle
{
    public HostHandle() : base(Native.br_host_free) { }
    public HostHandle(IntPtr h) : this() => Set(h);
}

internal sealed class GridReaderHandle : NativeHandle
{
    public GridReaderHandle() : base(Native.br_grid_reader_free) { }
    public GridReaderHandle(IntPtr h) : this() => Set(h);
}

[StructLayout(LayoutKind.Sequential)]
internal unsafe struct CoreCallbacks
{
    public IntPtr Ctx;
    public delegate* unmanaged<IntPtr, uint, uint, byte*, int> Read;
    public delegate* unmanaged<IntPtr, uint, void> SetKeys;
    public delegate* unmanaged<IntPtr, void> RunFrame;
    public delegate* unmanaged<IntPtr, uint> Frame;
}

/// <summary>A C# IMemory (or ICore) the native bridge reads through callbacks. An exception
/// the memory throws is kept and rethrown once the native call returns.</summary>
internal sealed unsafe class CallbackMemory : IDisposable
{
    readonly IMemory _mem;
    GCHandle _self;
    Exception? _error;
    public MemoryHandle Handle { get; }

    public CallbackMemory(IMemory mem)
    {
        _mem = mem;
        _self = GCHandle.Alloc(this);
        var cb = new CoreCallbacks { Ctx = GCHandle.ToIntPtr(_self), Read = &Read };
        if (mem is ICore)
        {
            cb.SetKeys = &SetKeys;
            cb.RunFrame = &RunFrame;
            cb.Frame = &Frame;
        }
        Handle = new MemoryHandle(Native.Check(Native.br_memory_callbacks(&cb)));
    }

    static CallbackMemory Self(IntPtr ctx) => (CallbackMemory)GCHandle.FromIntPtr(ctx).Target!;

    [UnmanagedCallersOnly]
    static int Read(IntPtr ctx, uint address, uint n, byte* dst)
    {
        var self = Self(ctx);
        try
        {
            // the sizes of U8, U16 and U32 go through them, as the C# bridge read them (a
            // memory may answer those on their own, as a test's stand-in does)
            var mem = self._mem;
            switch (n)
            {
                case 1: dst[0] = mem.U8(address); return 1;
                case 2: { ushort v = mem.U16(address); dst[0] = (byte)v; dst[1] = (byte)(v >> 8); return 1; }
                case 4:
                {
                    uint v = mem.U32(address);
                    dst[0] = (byte)v; dst[1] = (byte)(v >> 8); dst[2] = (byte)(v >> 16); dst[3] = (byte)(v >> 24);
                    return 1;
                }
            }
            var b = mem.Read(address, (int)n);
            if (b.Length < n) return 0;
            b.AsSpan(0, (int)n).CopyTo(new Span<byte>(dst, (int)n));
            return 1;
        }
        catch (Exception e)
        {
            self._error ??= e;
            return 0;
        }
    }

    [UnmanagedCallersOnly]
    static void SetKeys(IntPtr ctx, uint keys) => Invoke(ctx, c => c.SetKeys(keys));

    [UnmanagedCallersOnly]
    static void RunFrame(IntPtr ctx) => Invoke(ctx, c => c.RunFrame());

    [UnmanagedCallersOnly]
    static uint Frame(IntPtr ctx)
    {
        uint f = 0;
        Invoke(ctx, c => f = c.Frame);
        return f;
    }

    static void Invoke(IntPtr ctx, Action<ICore> a)
    {
        var s = Self(ctx);
        try { a((ICore)s._mem); }
        catch (Exception e) { s._error ??= e; }
    }

    /// <summary>Run a native call, rethrowing what the memory threw during it if the call failed
    /// (native code may also have handled a read it couldn't make).</summary>
    public T Call<T>(Func<MemoryHandle, T> f)
    {
        _error = null;
        T result;
        try { result = f(Handle); }
        catch (BridgeException) when (_error != null) { ExceptionDispatchInfo.Throw(_error); throw; }
        return result;
    }

    public void Dispose()
    {
        Handle.Dispose();
        if (_self.IsAllocated) _self.Free();
    }

    /// <summary>Run f over mem: an emulator's own memory, or callbacks.</summary>
    public static T Use<T>(IMemory mem, Func<MemoryHandle, T> f)
    {
        if (mem is GbaCore core) return f(core.NativeMemory);
        using var cb = new CallbackMemory(mem);
        return cb.Call(f);
    }
}
