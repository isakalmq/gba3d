#include "presentation.hpp"

#include <algorithm>
#include <cmath>
#include <set>

using namespace emerald;

namespace gba3d {

namespace {
/// sJumpY_High (event_object_movement.c) over its 12 px peak.
constexpr float JumpY[] = {4 / 12.f, 6 / 12.f, 8 / 12.f, 10 / 12.f, 11 / 12.f, 1, 1, 1,
                           11 / 12.f, 10 / 12.f, 9 / 12.f, 8 / 12.f, 6 / 12.f, 4 / 12.f, 0, 0};
constexpr int JumpYCount = sizeof(JumpY) / sizeof(JumpY[0]);
}  // namespace

float Presentation::Track::progress(double frame) const {
    if (duration <= 0) return 1.f;
    return std::clamp(static_cast<float>((frame - start_frame) / duration), 0.f, 1.f);
}

float Presentation::Track::hop(double frame) const {
    if (!jump) return 0;
    float f = progress(frame) * 32.f;   // the game's sTimer
    float k = (f - 1.f) / 2.f;          // entry k is shown around frame 2k + 1
    if (k < 0) return JumpY[0] * f;     // ease in from the ground over the first frame
    int i = static_cast<int>(k);
    if (i >= JumpYCount - 1) return JumpY[JumpYCount - 1];
    return JumpY[i] + (JumpY[i + 1] - JumpY[i]) * (k - i);
}

void Presentation::reset(const Snapshot& s) {
    tracks_.clear();
    player_ = nullptr;
    frame_ = s.frame;
    stale_ = true;
    update(s);
}

void Presentation::update(const Snapshot& s) {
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
        snap = false;
    }
    stale_ = false;
    map_ = {s.map_group, s.map_num};
    sync(s, snap);
}

void Presentation::sync(const Snapshot& s, bool snap) {
    std::set<int> seen;
    for (const auto& o : s.objects) {
        seen.insert(o.slot);
        TileVec tile(static_cast<float>(o.x), static_cast<float>(o.y));
        auto it = tracks_.find(o.slot);
        if (it == tracks_.end() || it->second.gfx_id != o.gfx_id || it->second.local_id != o.local_id) {
            Track fresh;
            fresh.from = fresh.to = fresh.game_tile = tile;
            fresh.start_frame = s.frame;
            it = tracks_.insert_or_assign(o.slot, fresh).first;
        }
        Track& t = it->second;
        t.slot = o.slot;
        t.local_id = o.local_id;
        t.gfx_id = o.gfx_id;
        t.trainer_type = o.trainer_type;
        t.is_player = o.is_player;
        t.facing = o.facing;
        t.visible = !o.invisible;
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
                // second move lands on `to` and needs nothing.
                t.jump = o.jumping && dist == 1;
                t.to = t.jump ? tile + (tile - was) : tile;
                t.start_frame = s.frame;
                // the game's own word on running: holding B walks where running isn't allowed (indoors)
                bool running = o.is_player && s.player && s.player->running && !s.player->surfing;
                // how long the game takes over the step (16 walking, 8 running, 4 at a Mach
                // Bike's top speed...), or the walk's or run's when it doesn't say
                t.duration = t.jump ? 32 : o.step_frames > 0 ? o.step_frames : running ? 8 : 16;
            }
        }
    }
    std::erase_if(tracks_, [&](const auto& kv) { return !seen.contains(kv.first); });
    player_ = nullptr;
    if (s.player)
        if (auto it = tracks_.find(s.player->object_slot); it != tracks_.end()) player_ = &it->second;
}

}  // namespace gba3d
