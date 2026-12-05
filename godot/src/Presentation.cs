// Presentation state shared by every view: where to *draw* the player and NPCs between
// tiles. The game only knows tiles; this turns tile changes into smooth movement, timed
// to the game's own step lengths (16 frames walking, 8 running, 32 for a ledge jump). Views (2D, 3D, anything
// later) read positions from here, so they always agree with each other.
//
// This is the only state the client keeps, and it is purely visual: if it ever disagrees
// with the snapshot, the snapshot wins (tracks snap after warps and on long jumps).
//
// Map changes: walking across a connection only renumbers the coordinates, so the tracks
// move with them (Snapshot.MapShift) and the step that crossed carries on. While no map is
// loaded (a warp's map load, a battle, a full-screen menu) the snapshot's objects aren't the
// map's, so the tracks keep showing the last ones (the screen fade or the GBA screen covers
// them) and snap to the game once the map is back.
using System;
using System.Collections.Generic;
using Emerald.Bridge;
using Godot;

namespace Gba3d;

public sealed class Presentation
{
    public sealed class Track
    {
        public int Slot, LocalId, GfxId, TrainerType;
        public bool IsPlayer;
        /// <summary>False while the game hides the object (e.g. the player in a doorway).</summary>
        public bool Visible = true;
        public Dir Facing;
        public Vector2 From, To;       // tile coordinates (tile centre = x + 0.5)
        /// <summary>The tile the game last put the object on. Usually To, but during a ledge
        /// jump the game holds it on the ledge tile until halfway while To is the landing tile.</summary>
        public Vector2 GameTile;
        public uint StartFrame;
        public int Duration = 16;
        public bool Jump;

        /// <summary>Position in tiles at frame (fractional frames allowed).</summary>
        public Vector2 At(double frame)
        {
            return From.Lerp(To, Progress(frame));
        }

        /// <summary>How far through its step the object is, 0..1.</summary>
        public float Progress(double frame) =>
            Duration <= 0 ? 1f : Mathf.Clamp((float)((frame - StartFrame) / Duration), 0f, 1f);

        /// <summary>The height of a ledge jump, 0 on the ground and 1 at the top (12 px on the
        /// GBA), for views that want a hop. It follows the GBA's own curve (sJumpY_High: one
        /// entry per 2 frames of the 32), which rises fast, hangs, and lands a little early.</summary>
        public float Hop(double frame)
        {
            if (!Jump) return 0;
            float f = Progress(frame) * 32f;              // the game's sTimer
            float k = (f - 1f) / 2f;                       // entry k is shown around frame 2k + 1
            if (k < 0) return JumpY[0] * f;                // ease in from the ground over the first frame
            int i = (int)k;
            if (i >= JumpY.Length - 1) return JumpY[^1];
            return Mathf.Lerp(JumpY[i], JumpY[i + 1], k - i);
        }

        /// <summary>sJumpY_High (event_object_movement.c) over its 12 px peak.</summary>
        static readonly float[] JumpY = Array.ConvertAll(new[] { 4, 6, 8, 10, 11, 12, 12, 12, 11, 10, 9, 8, 6, 4, 0, 0 }, v => v / 12f);
    }

    readonly Dictionary<int, Track> _tracks = new();
    (int, int) _map = (-1, -1);
    bool _stale = true;   // the tracks are from before a gap with no map loaded: snap on its return
    public uint Frame { get; private set; }

    public IEnumerable<Track> Tracks => _tracks.Values;
    public Track? Player { get; private set; }

    public void Reset(Snapshot s)
    {
        _tracks.Clear();
        Player = null;
        Frame = s.Frame;
        _stale = true;
        Update(s);
    }

    public void Update(FrameResult r, MapGrid? grid) => Update(r.Snapshot);

    void Update(Snapshot s)
    {
        Frame = s.Frame;
        if (!s.MapLoaded)
        {
            _stale = true;   // hold the last picture
            return;
        }
        bool mapChanged = (s.MapGroup, s.MapNum) != _map;
        bool snap = _stale || mapChanged;
        if (!_stale && mapChanged && s.MapShift is { } shift)
        {
            // same world, new coordinates: move the tracks along so steps in progress carry on
            var d = new Vector2(shift.Dx, shift.Dy);
            foreach (var t in _tracks.Values) { t.From += d; t.To += d; t.GameTile += d; }
            snap = false;
        }
        _stale = false;
        _map = (s.MapGroup, s.MapNum);
        Sync(s, snap);
    }

    void Sync(Snapshot s, bool snap)
    {
        var seen = new HashSet<int>();
        foreach (var o in s.Objects)
        {
            seen.Add(o.Slot);
            var tile = new Vector2(o.X, o.Y);
            if (!_tracks.TryGetValue(o.Slot, out var t) || t.GfxId != o.GfxId || t.LocalId != o.LocalId)
            {
                t = new Track { From = tile, To = tile, GameTile = tile, StartFrame = s.Frame };
                _tracks[o.Slot] = t;
            }
            t.Slot = o.Slot; t.LocalId = o.LocalId; t.GfxId = o.GfxId; t.TrainerType = o.TrainerType;
            t.IsPlayer = o.IsPlayer; t.Facing = o.Facing; t.Visible = !o.Invisible;
            if (t.GameTile != tile)
            {
                float dist = Math.Abs(tile.X - t.GameTile.X) + Math.Abs(tile.Y - t.GameTile.Y);
                var was = t.GameTile;
                t.GameTile = tile;
                if (snap || dist > 2)
                {
                    t.From = t.To = tile;   // teleport / warp / map shift: snap, never animate
                    t.Jump = false;
                }
                else if (tile != t.To)
                {
                    t.From = t.At(s.Frame);
                    // A ledge jump moves the game's coordinates onto the ledge tile first and on to
                    // the landing tile halfway through, so the step goes one more tile along; the
                    // second move lands on To and needs nothing.
                    t.Jump = o.Jumping && dist == 1;
                    t.To = t.Jump ? tile + (tile - was) : tile;
                    t.StartFrame = s.Frame;
                    // the game's own word on running: holding B walks where running isn't allowed (indoors)
                    bool running = o.IsPlayer && s.Player is { Running: true, Surfing: false };
                    t.Duration = t.Jump ? 32 : running ? 8 : 16;
                }
            }
        }
        foreach (var slot in new List<int>(_tracks.Keys))
            if (!seen.Contains(slot)) _tracks.Remove(slot);
        Player = s.Player is { } p && _tracks.TryGetValue(p.ObjectSlot, out var pt) ? pt : null;
    }

    /// <summary>Current frame plus the physics interpolation fraction, for smooth rendering above 60 fps.</summary>
    public double RenderFrame => Frame + Engine.GetPhysicsInterpolationFraction();
}
