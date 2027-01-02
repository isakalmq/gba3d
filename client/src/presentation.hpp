// Presentation state shared by every view: where to *draw* the player and NPCs between
// tiles. The game only knows tiles; this turns tile changes into smooth movement, timed
// to the game's own step lengths (16 frames walking, 8 running, 32 for a ledge jump). Views (2D, 3D, anything
// later) read positions from here, so they always agree with each other.
//
// This is the only state the client keeps, and it is purely visual: if it ever disagrees
// with the snapshot, the snapshot wins (tracks snap after warps and on long jumps).
//
// Map changes: walking across a connection only renumbers the coordinates, so the tracks
// move with them (Snapshot::map_shift) and the step that crossed carries on. While no map is
// loaded (a warp's map load, a battle, a full-screen menu) the snapshot's objects aren't the
// map's, so the tracks keep showing the last ones (the screen fade or the GBA screen covers
// them) and snap to the game once the map is back.
#pragma once

#include <cstdint>
#include <map>
#include <optional>
#include <utility>
#include <vector>

#include "bursts.hpp"
#include "floats.hpp"
#include "snapshot.hpp"

namespace gba3d {

/// A point in tile coordinates. Plain C++ (no Godot), so Presentation can be tested on its
/// own; views turn it into a godot::Vector2 where they draw.
struct TileVec {
    float x = 0, y = 0;

    TileVec() = default;
    TileVec(float x_, float y_) : x(x_), y(y_) {}
    TileVec operator+(TileVec o) const { return {x + o.x, y + o.y}; }
    TileVec operator-(TileVec o) const { return {x - o.x, y - o.y}; }
    TileVec& operator+=(TileVec o) { return *this = *this + o; }
    bool operator==(const TileVec&) const = default;
    TileVec lerp(TileVec to, float t) const { return {x + (to.x - x) * t, y + (to.y - y) * t}; }
};

class Presentation {
public:
    struct Track {
        int slot = 0, local_id = 0, gfx_id = 0, trainer_type = 0;
        bool is_player = false;
        /// False while the game hides the object (e.g. the player in a doorway).
        bool visible = true;
        emerald::Dir facing = emerald::Dir::South;
        TileVec from, to;   // tile coordinates (tile centre = x + 0.5)
        /// The tile the game last put the object on. Usually `to`, but during a ledge jump the
        /// game holds it on the ledge tile until halfway while `to` is the landing tile.
        TileVec game_tile;
        int level = 0;   // which of a bridge's two levels it is on (ObjectInfo::level)
        std::optional<emerald::PlantInfo> plant;   // what grows there, for a berry tree
        uint32_t start_frame = 0;
        int duration = 16;
        bool jump = false;
        bool unearthed = false;                   // out of the ground they were buried in
        bool buried = false;                      // hidden in the ground up to the top of the head
        std::optional<uint32_t> emerged;          // the frame they began to jump out of it
        emerald::Emote emote = emerald::Emote::None;   // the icon over their head
        uint32_t emote_start = 0;                      // the frame it popped up

        /// Position in tiles at frame (fractional frames allowed).
        TileVec at(double frame) const { return from.lerp(to, progress(frame)); }
        /// How far through its step the object is, 0..1.
        float progress(double frame) const;
        /// The height of a ledge jump, 0 on the ground and 1 at the top (12 px on the GBA), for
        /// views that want a hop. It follows the GBA's own curve (sJumpY_High: one entry per 2
        /// frames of the 32), which rises fast, hangs, and lands a little early.
        float hop(double frame) const;
        /// How deep in the ground the object is: 1 while it is buried, 0 out of it. It comes out in the
        /// first half of its jump in place.
        float sunk(double frame) const;
        /// How far up from its place over the head the emote's icon is, in tiles: it pops up and drops back
        /// (SpriteCB_TrainerIcons: 5 pixels up at first, and one less every frame until it is back).
        float emote_rise(double frame) const;
        /// Takes over what the object is and looks like at frame: everything but where it is.
        void show(const emerald::ObjectInfo& o, uint32_t frame, bool snap);
    };

    /// Tracks by object slot.
    const std::map<int, Track>& tracks() const { return tracks_; }
    const Track* player() const { return player_; }
    uint32_t frame() const { return frame_; }
    /// How far open the door on tile (x, y) is at frame (fractional frames allowed), from 0
    /// (closed) to 1.
    float door_open(int x, int y, double frame) const;

    /// How far the heap on tile (x, y) is scattered at frame, from 0 (whole) to 1 (gone): someone buried in
    /// it who comes out takes it apart.
    float scattered(int x, int y, double frame) const;

    /// What floats on this map and gives under people (floats.hpp). The bodies are the grid's:
    /// place them again whenever it changes.
    void place_floats(const std::vector<FloatingBody>& bodies) { floats_.place(bodies, footing(frame_)); }
    /// How a log lies at frame, and how high people stand on tile (x, y) of one (Floats).
    std::optional<FloatPose> float_pose(int x, int y, size_t log, double frame) const {
        return floats_.pose(x, y, log, ahead(frame));
    }
    std::optional<float> float_top(int x, int y, double frame) const { return floats_.top(x, y, ahead(frame)); }

    /// What splashed, puffed or rustled lately on this map (bursts.hpp), and whose particles may still fly.
    const std::vector<Burst>& bursts() const { return bursts_.all(); }

    void reset(const emerald::Snapshot& s);
    void update(const emerald::Snapshot& s);

private:
    void sync(const emerald::Snapshot& s, bool snap);
    /// Where the player's weight is.
    std::optional<std::pair<float, float>> footing(double frame) const;
    float ahead(double frame) const;

    std::map<int, Track> tracks_;
    std::vector<emerald::Door> doors_;   // as of frame_
    const Track* player_ = nullptr;
    Floats floats_;
    Bursts bursts_;
    std::pair<int, int> map_{-1, -1};
    bool stale_ = true;   // the tracks are from before a gap with no map loaded: snap on its return
    uint32_t frame_ = 0;
};

}  // namespace gba3d
