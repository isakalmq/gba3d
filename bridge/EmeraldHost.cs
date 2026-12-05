// The frame-locked host loop: raw keys + intents -> one emulated frame -> snapshot -> events.
// The client calls Step() and the emulator advances by exactly
// one frame; holding the game (e.g. for a 3D door animation) is simply not calling Step().
// Snapshots are only taken from frames the game finished: when its work runs over the end of
// a frame (a map load), the last snapshot stands until it has caught up.
using System;
using System.Collections.Generic;
using System.Text;

namespace Emerald.Bridge;

public sealed record FrameResult(Snapshot Snapshot, IReadOnlyList<GameEvent> Events,
                                 IReadOnlyList<Intent> Finished, Intent? Current, uint Keys);

public sealed class EmeraldHost : IDisposable
{
    public ICore Core { get; }
    public EmeraldData Data { get; }
    public Controller Controller { get; } = new();
    public Snapshot Snapshot { get; private set; } = null!;
    public MapGrid? Grid { get; private set; }
    /// <summary>Incremented whenever Grid is replaced with different contents (for views that build meshes).</summary>
    public int GridVersion { get; private set; }
    /// <summary>The ground's heights on Grid, worked out from the cliffs it draws (solved when first
    /// asked for after each new Grid).</summary>
    public MapShape? Shape => Grid is not { } g ? null : _shape?.version == GridVersion ? _shape.Value.shape
        : (_shape = (MapShape.Solve(g, Shapes), GridVersion)).Value.shape;
    /// <summary>The game's cliff metatiles (TileShapes), for MapShape.</summary>
    public TileShapes Shapes { get; }
    (MapShape shape, int version)? _shape;
    /// <summary>Passthrough buttons from the client (DIRECT/SCREEN modes, manual play).</summary>
    public uint RawKeys { get; set; }
    /// <summary>Frames in a row the game may leave unfinished before snapshots are taken anyway,
    /// so a game that never looks finished can't freeze the client.</summary>
    public const int MaxUnfinishedFrames = 30;
    readonly GridReader _grids;
    int _unfinished;

    public EmeraldHost(ICore core, EmeraldData? data = null, bool checkRom = true)
    {
        Core = core;
        Data = data ?? EmeraldData.Load();
        if (checkRom)
        {
            var code = Encoding.ASCII.GetString(core.Read(Data.Sym["RomHeaderGameCode"], 4));
            if (code != Data.GameCode)
                throw new InvalidOperationException($"ROM game code is '{code}'; this needs Pokémon Emerald (US), game code {Data.GameCode}");
        }
        _grids = new GridReader(Data);
        Shapes = TileShapes.For(Data);
        Refresh(continued: false);
    }

    public static EmeraldHost Open(string rom, string? save = null) => new(new GbaCore(rom, save));

    /// <param name="continued">The game ran on from the current snapshot (a frame), rather than
    /// starting fresh (opening, loading a state).</param>
    void Refresh(bool continued = true)
    {
        // A long piece of work, like loading the next map when the player walks across a
        // connection, runs over the end of the frame and leaves memory half updated (new map
        // id, objects not moved yet, map buffer half filled). Keep the last snapshot then.
        if (SnapshotReader.FrameFinished(Core, Data)) _unfinished = 0;
        else if (continued && ++_unfinished <= MaxUnfinishedFrames)
        {
            Snapshot = Snapshot with { Frame = Core.Frame, MapShift = null };
            return;
        }
        Snapshot = SnapshotReader.Read(Core, Data, Core.Frame, prev: continued ? Snapshot : null);
        // Whenever the map is loaded, not only when the player can act: after a warp the new
        // map fades in and the player walks out of the door with controls locked (TRANSITION),
        // and the views must already show the new map then.
        if (Snapshot.MapLoaded && _grids.Read(Core) is { } g)
        {
            if (Grid == null || Grid.Width != g.Width || Grid.Height != g.Height ||
                !Grid.Blocks.AsSpan().SequenceEqual(g.Blocks) || Grid.Connections != g.Connections)
            {
                Grid = g;
                GridVersion++;
            }
        }
    }

    public Intent Submit(Intent intent, bool replace = true) => Controller.Submit(intent, replace);
    public void Cancel(string reason = "cancelled") => Controller.Cancel(reason);

    public FrameResult Step(uint? rawKeys = null)
    {
        if (rawKeys is uint rk) RawKeys = rk;
        var prev = Snapshot;
        // Manual input in the overworld overrides a running intent.
        if (RawKeys != 0 && Controller.Current != null && prev.Mode == Mode.Overworld)
            Controller.Cancel("user_input");
        uint keys = Controller.Step(prev) | RawKeys;
        Core.SetKeys(keys);
        Core.RunFrame();
        Refresh();
        return new FrameResult(Snapshot, Events.Diff(prev, Snapshot), Controller.DrainFinished(), Controller.Current, keys);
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
        Cancel("state_loaded");
        Refresh(continued: false);
    }

    public void Dispose() => Core.Dispose();
}
