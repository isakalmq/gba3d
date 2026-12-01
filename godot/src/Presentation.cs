// Presentation state shared by every view: where to *draw* the player and NPCs between
// tiles. The game only knows tiles; this turns tile changes into smooth movement, timed
// to the game's own step lengths (16 frames walking, 8 running). Views (2D, 3D, anything
// later) read positions from here, so they always agree with each other.
//
// This is the only state the client keeps, and it is purely visual: if it ever disagrees
// with the snapshot, the snapshot wins (tracks snap on map changes and long jumps).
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
        public Dir Facing;
        public Vector2 From, To;       // tile coordinates (tile centre = x + 0.5)
        public uint StartFrame;
        public int Duration = 16;
        public bool Jump;

        /// <summary>Position in tiles at frame (fractional frames allowed).</summary>
        public Vector2 At(double frame)
        {
            float t = Duration <= 0 ? 1f : Mathf.Clamp((float)((frame - StartFrame) / Duration), 0f, 1f);
            return From.Lerp(To, t);
        }

        /// <summary>0..1..0 arc during a ledge jump, for views that want a hop.</summary>
        public float Hop(double frame)
        {
            if (!Jump) return 0;
            float t = Mathf.Clamp((float)((frame - StartFrame) / Duration), 0f, 1f);
            return Mathf.Sin(t * Mathf.Pi);
        }
    }

    readonly Dictionary<int, Track> _tracks = new();
    (int, int) _map = (-1, -1);
    public uint Frame { get; private set; }

    public IEnumerable<Track> Tracks => _tracks.Values;
    public Track? Player { get; private set; }

    public void Reset(Snapshot s)
    {
        _tracks.Clear();
        _map = (s.MapGroup, s.MapNum);
        Frame = s.Frame;
        Sync(s, keys: 0, snap: true);
    }

    public void Update(FrameResult r, MapGrid? grid)
    {
        var s = r.Snapshot;
        Frame = s.Frame;
        bool mapChanged = (s.MapGroup, s.MapNum) != _map;
        _map = (s.MapGroup, s.MapNum);
        Sync(s, r.Keys, snap: mapChanged);
    }

    void Sync(Snapshot s, uint keys, bool snap)
    {
        var seen = new HashSet<int>();
        foreach (var o in s.Objects)
        {
            seen.Add(o.Slot);
            var tile = new Vector2(o.X, o.Y);
            if (!_tracks.TryGetValue(o.Slot, out var t) || t.GfxId != o.GfxId || t.LocalId != o.LocalId)
            {
                t = new Track { From = tile, To = tile, StartFrame = s.Frame };
                _tracks[o.Slot] = t;
            }
            t.Slot = o.Slot; t.LocalId = o.LocalId; t.GfxId = o.GfxId; t.TrainerType = o.TrainerType;
            t.IsPlayer = o.IsPlayer; t.Facing = o.Facing;
            if (t.To != tile)
            {
                float dist = Math.Abs(tile.X - t.To.X) + Math.Abs(tile.Y - t.To.Y);
                if (snap || dist > 2)
                {
                    t.From = t.To = tile;   // teleport / warp / map shift: snap, never animate
                    t.Jump = false;
                }
                else
                {
                    t.From = t.At(s.Frame);
                    t.To = tile;
                    t.StartFrame = s.Frame;
                    t.Jump = dist == 2;
                    bool running = o.IsPlayer && (keys & Keys.B) != 0 && s.Player is { HasRunningShoes: true, Surfing: false };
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
