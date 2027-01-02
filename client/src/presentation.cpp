#include "presentation.hpp"

#include <algorithm>
#include <cmath>
#include <set>

using namespace emerald;

namespace gba3d {

namespace {
/// The jump curve (gen3::JumpHigh) over its peak.
constexpr int JumpYCount = sizeof(gen3::JumpHigh) / sizeof(gen3::JumpHigh[0]);
float jump_y(int i) { return static_cast<float>(gen3::JumpHigh[i]) / gen3::JumpHighPeak; }

/// How high a jump is at entry k of the curve (fractional entries allowed).
float jump_at(float k) {
    if (k < 0) return jump_y(0) * (k + 1);   // ease in from the ground
    int i = static_cast<int>(k);
    if (i >= JumpYCount - 1) return jump_y(JumpYCount - 1);
    return jump_y(i) + (jump_y(i + 1) - jump_y(i)) * (k - i);
}
}  // namespace

float Presentation::Track::progress(double frame) const {
    if (duration <= 0) return 1.f;
    return std::clamp(static_cast<float>((frame - start_frame) / duration), 0.f, 1.f);
}

float Presentation::Track::hop(double frame) const {
    if (emerged && !buried) {   // a jump in place shows an entry a frame
        const float f = static_cast<float>(frame - *emerged);
        if (f < gen3::InPlaceJumpFrames) return jump_at(std::max(f, 0.f) - 1);
    }
    if (!jump) return 0;
    float f = progress(frame) * gen3::JumpFrames;   // the game's sTimer
    if (f < 1) return jump_y(0) * f;                // ease in from the ground over the first frame
    return jump_at((f - 1.f) / 2.f);                // entry k is shown around frame 2k + 1
}

float Presentation::Track::sunk(double frame) const {
    if (buried) return 1;
    if (!emerged) return 0;
    return 1 - std::clamp(static_cast<float>(frame - *emerged) / (gen3::InPlaceJumpFrames / 2.f), 0.f, 1.f);
}

float Presentation::Track::emote_rise(double frame) const {
    if (emote == Emote::None) return 0;
    // the sum of speeds that go down by one a frame, back at 0 after twice the first and one more
    const float f = std::max(0.f, static_cast<float>(frame - emote_start));
    return std::max(0.f, f * static_cast<float>(2 * gen3::EmoteSpeed + 1) - f * f) / 2.f / 16.f;
}

float Presentation::door_open(int x, int y, double frame) const {
    for (const Door& door : doors_)
        if (door.x == x && door.y == y)
            return std::clamp(door.open + door.speed * static_cast<float>(frame - frame_), 0.f, 1.f);
    return 0;
}

float Presentation::scattered(int x, int y, double frame) const {
    for (const auto& [slot, t] : tracks_)
        if (t.unearthed && t.game_tile == TileVec(static_cast<float>(x), static_cast<float>(y)))
            return 1 - t.sunk(frame);
    return 0;
}

std::optional<std::pair<float, float>> Presentation::footing(double frame) const {
    if (!player_) return std::nullopt;
    const TileVec at = player_->at(frame);
    return std::pair{at.x, at.y};
}

float Presentation::ahead(double frame) const { return std::clamp(static_cast<float>(frame - frame_), 0.f, 1.f); }

void Presentation::reset(const Snapshot& s) {
    tracks_.clear();
    floats_.clear();
    doors_.clear();
    player_ = nullptr;
    frame_ = s.frame;
    stale_ = true;
    update(s);
}

void Presentation::update(const Snapshot& s) {
    const bool passed = s.frame != frame_;
    frame_ = s.frame;
    if (!s.map_loaded) {
        stale_ = true;   // hold the last picture
        return;
    }
    bool map_changed = std::pair(s.map_group, s.map_num) != map_;
    bool snap = stale_ || map_changed;
    if (!stale_ && map_changed && s.map_shift) {
        // same world, new coordinates: move the tracks along so steps in progress carry on
        TileVec d(static_cast<float>(s.map_shift->dx), static_cast<float>(s.map_shift->dy));
        for (auto& [_, t] : tracks_) {
            t.from += d;
            t.to += d;
            t.game_tile += d;
        }
        bursts_.shift(*s.map_shift);
        snap = false;
    }
    stale_ = false;
    doors_ = s.doors;
    map_ = {s.map_group, s.map_num};
    sync(s, snap);
    if (snap) bursts_.clear();
    bursts_.update(s.effects, frame_);
    if (map_changed) floats_.clear();   // until the new map's are placed
    if (passed) floats_.step(footing(frame_));
}

void Presentation::Track::show(const emerald::ObjectInfo& o, uint32_t frame, bool snap) {
    slot = o.slot;
    local_id = o.local_id;
    gfx_id = o.gfx_id;
    plant = o.plant;
    trainer_type = o.trainer_type;
    is_player = o.is_player;
    facing = o.facing;
    level = o.level;
    visible = !o.invisible;
    if (o.buried) emerged.reset();
    else if (buried && !snap) emerged = frame;
    buried = o.buried;
    unearthed = o.unearthed;
    if (o.emote != emote) emote_start = frame;
    emote = o.emote;
}

void Presentation::sync(const Snapshot& s, bool snap) {
    std::set<int> seen;
    for (const auto& o : s.objects) {
        seen.insert(o.slot);
        TileVec tile(static_cast<float>(o.x), static_cast<float>(o.y));
        auto it = tracks_.find(o.slot);
        // another sprite in the slot is someone else, but the player changes theirs mid-step (Surf, a bike)
        const bool same = it != tracks_.end() && it->second.local_id == o.local_id &&
                          (it->second.gfx_id == o.gfx_id || (o.is_player && it->second.is_player));
        if (!same) {
            Track fresh;
            fresh.from = fresh.to = fresh.game_tile = tile;
            fresh.start_frame = s.frame;
            it = tracks_.insert_or_assign(o.slot, fresh).first;
        }
        Track& t = it->second;
        t.show(o, s.frame, snap);
        if (t.game_tile != tile) {
            float dist = std::abs(tile.x - t.game_tile.x) + std::abs(tile.y - t.game_tile.y);
            TileVec was = t.game_tile;
            t.game_tile = tile;
            if (snap || dist > 2) {
                t.from = t.to = tile;   // teleport / warp / map shift: snap, never animate
                t.jump = false;
            } else if (tile != t.to) {
                t.from = t.at(s.frame);
                // A ledge jump moves the game's coordinates onto the ledge tile first and on to
                // the landing tile halfway through, so the step goes one more tile along; the
                // second move lands on `to` and needs nothing. The jump onto the Pokémon the player
                // surfs on, or off it, is as high and as long but goes one tile.
                t.jump = (o.jumping || o.mounting) && dist == 1;
                t.to = t.jump && o.jumping ? tile + (tile - was) : tile;
                t.start_frame = s.frame;
                // the game's own word on running: holding B walks where running isn't allowed (indoors)
                bool running = o.is_player && s.player && s.player->running && !s.player->surfing;
                // how long the game takes over the step (16 walking, 8 running, 4 at a Mach
                // Bike's top speed...), or the walk's or run's when it doesn't say
                t.duration = t.jump              ? gen3::JumpFrames
                             : o.step_frames > 0 ? o.step_frames
                             : running           ? gen3::RunFrames
                                                 : gen3::WalkFrames;
            }
        }
    }
    std::erase_if(tracks_, [&](const auto& kv) { return !seen.contains(kv.first); });
    player_ = nullptr;
    if (s.player)
        if (auto it = tracks_.find(s.player->object_slot); it != tracks_.end()) player_ = &it->second;
}

} // namespace gba3d
