// P/Invoke over the C++ bridge's C API (native/capi/gba3d.h), in native/libgba3d.so beside
// the emulator. The C# types keep their shape; the work happens in C++.
using System;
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

    public static string LastError => Marshal.PtrToStringUTF8(br_last_error()) ?? "";

    /// <summary>p, or a BridgeException with the native error if it is null.</summary>
    public static IntPtr Check(IntPtr p) => p != IntPtr.Zero ? p : throw new BridgeException(LastError);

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
