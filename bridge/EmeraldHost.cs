// The frame-locked host loop: raw keys + intents -> one emulated frame -> snapshot -> events.
// The client calls Step() and the emulator advances by exactly
// one frame; holding the game (e.g. for a 3D door animation) is simply not calling Step().
// Snapshots are only taken from frames the game finished: when its work runs over the end of
// a frame (a map load), the last snapshot stands until it has caught up.
// The loop runs in the native bridge (native/src/host.cpp); this class drives it.
using System;
using System.Collections.Generic;
using System.Text.Json;

namespace Emerald.Bridge;

public sealed record FrameResult(Snapshot Snapshot, IReadOnlyList<GameEvent> Events,
                                 IReadOnlyList<Intent> Finished, Intent? Current, uint Keys);

public sealed class EmeraldHost : IDisposable
{
    public ICore Core { get; }
    public EmeraldData Data { get; }
    public Controller Controller { get; }
    public Snapshot Snapshot { get; private set; } = null!;
    public MapGrid? Grid { get; private set; }
    /// <summary>Incremented whenever Grid is replaced with different contents (for views that build meshes).</summary>
    public int GridVersion { get; private set; }
    /// <summary>Passthrough buttons from the client (DIRECT/SCREEN modes, manual play).</summary>
    public uint RawKeys
    {
        get => Native.br_host_raw_keys(_host);
        set => Native.br_host_set_raw_keys(_host, value);
    }
    /// <summary>Frames in a row the game may leave unfinished before snapshots are taken anyway,
    /// so a game that never looks finished can't freeze the client.</summary>
    public const int MaxUnfinishedFrames = 30;

    readonly CallbackMemory? _callbacks;   // a C# core's
    readonly MemoryHandle _core;
    readonly HostHandle _host;

    public EmeraldHost(ICore core, EmeraldData? data = null, bool checkRom = true)
    {
        Core = core;
        Data = data ?? EmeraldData.Load();
        if (core is GbaCore g) _core = g.NativeMemory;
        else
        {
            _callbacks = new CallbackMemory(core);
            _core = _callbacks.Handle;
        }
        try
        {
            _host = new HostHandle(Call(() => Native.Check(Native.br_host_new(Data.Native, _core, checkRom ? 1 : 0))));
        }
        catch (BridgeException e) when (e.Message.StartsWith("ROM game code"))
        {
            _callbacks?.Dispose();
            throw new InvalidOperationException(e.Message);
        }
        Controller = new Controller(_host);
        Refresh(held: false);
    }

    public static EmeraldHost Open(string rom, string? save = null) => new(new GbaCore(rom, save));

    /// <summary>A native call that runs the core, which throws a BridgeException when it fails:
    /// what a C# core threw then, or the native error.</summary>
    T Call<T>(Func<T> f) => _callbacks != null ? _callbacks.Call(_ => f()) : f();

    void Refresh(bool held)
    {
        if (held) return;
        var h = new SnapshotHandle(Native.Check(Native.br_host_snapshot(_host)));
        Snapshot = SnapshotReader.FromNative(h, Data);
        int version = Native.br_host_grid_version(_host);
        if (version != GridVersion || Grid == null)
        {
            var g = Native.CheckOrNull(Native.br_host_grid(_host));
            if (g != IntPtr.Zero) Grid = new MapGrid(new GridHandle(g), Data);
            GridVersion = version;
        }
    }

    public Intent Submit(Intent intent, bool replace = true) => Controller.Submit(intent, replace);
    public void Cancel(string reason = "cancelled") => Controller.Cancel(reason);

    public FrameResult Step(uint? rawKeys = null)
    {
        var json = Call(() => Native.TakeBytes(Native.br_host_step(_host, rawKeys.HasValue ? 1 : 0, rawKeys ?? 0)));
        using var doc = JsonDocument.Parse(json);
        var r = doc.RootElement;
        Controller.Apply(r.GetProperty("updates"));
        if (r.GetProperty("held").GetBoolean())
            Snapshot = Snapshot with { Frame = Core.Frame, MapShift = null };
        else Refresh(held: false);
        var finished = Controller.DrainFinished();
        return new FrameResult(Snapshot, Events.Parse(r.GetProperty("events")), finished, Controller.Current,
                               r.GetProperty("keys").GetUInt32());
    }

    /// <summary>Submit and step until the intent finishes (blocking helper for tools/tests).</summary>
    public Intent RunIntent(Intent intent, int maxFrames = 3000)
    {
        Submit(intent);
        for (int i = 0; i < maxFrames && !intent.Finished; i++) Step();
        if (!intent.Finished) Cancel("timeout");
        return intent;
    }

    public FrameResult? RunUntil(Func<FrameResult, bool> predicate, int maxFrames = 600)
    {
        for (int i = 0; i < maxFrames; i++)
        {
            var r = Step();
            if (predicate(r)) return r;
        }
        return null;
    }

    public void LoadState(byte[] state)
    {
        Core.LoadState(state);
        Call(() => Native.br_host_reset(_host, "state_loaded") != 0 ? 0 : throw new BridgeException(Native.LastError));
        Controller.TakeUpdates();
        Refresh(held: false);
    }

    public void Dispose()
    {
        _host.Dispose();
        _callbacks?.Dispose();
        Core.Dispose();
    }
}
