#include "host.hpp"

#include <algorithm>

namespace emerald {

Host::Host(Core& core, const Data& data, bool check_rom) : core_(core), data_(data), grids_(data) {
    error_ = core_.error();   // a region the emulator lacks
    if (error_.empty() && check_rom) {
        auto raw = core.bytes(data.symbols.RomHeaderGameCode, 4);
        std::string code(raw.begin(), raw.end());
        if (code != data.game_code)
            error_ = "ROM game code is '" + code + "'; this needs Pokémon Emerald (US), game code " + data.game_code;
    }
    if (error_.empty()) {
        refresh(false);
        check_reads();
    }
    // Views read the snapshot from the start, so there is always one, if only an empty one.
    if (!snapshot_) snapshot_ = std::make_shared<const Snapshot>();
}

bool Host::check_reads() {
    if (core_.error().empty()) return true;
    if (error_.empty()) error_ = core_.error();
    core_.clear_error();
    return false;
}

bool Host::refresh(bool continued) {
    // A long piece of work, like loading the next map when the player walks across a
    // connection, runs over the end of the frame and leaves memory half updated (new map id,
    // objects not moved yet, map buffer half filled). Keep the last snapshot then.
    if (frame_finished(core_, data_)) unfinished_ = 0;
    else if (continued && snapshot_ && ++unfinished_ <= MaxUnfinishedFrames) {
        auto held = std::make_shared<Snapshot>(*snapshot_);
        held->frame = core_.frame();
        held->map_shift.reset();
        snapshot_ = std::move(held);
        return true;
    }
    auto snap = std::make_shared<const Snapshot>(
        read_snapshot(core_, data_, core_.frame(), continued ? snapshot_.get() : nullptr));
    // Whenever the map is loaded, not only when the player can act: after a warp the new map
    // fades in and the player walks out of the door with controls locked (TRANSITION), and the
    // views must already show the new map then.
    // Decode the grid only when the buffer's bytes changed: almost every frame they haven't.
    std::optional<MapGrid> g;
    if (snap->map_loaded && (!grid_ || grids_.changed(core_))) g = grids_.read(core_);
    // A snapshot read with a failed read in it is not the game: keep the last good one.
    if (!core_.error().empty()) {
        grids_.forget();   // what it decoded wasn't kept
        return false;
    }
    snapshot_ = std::move(snap);
    if (g && (!grid_ || grid_->width != g->width || grid_->height != g->height || grid_->blocks != g->blocks ||
              grid_->connections != g->connections)) {
        grid_ = std::make_shared<const MapGrid>(std::move(*g));
        widen();
        grid_version_++;
    }
    return false;
}

void Host::set_grid_margin(int tiles) {
    tiles = std::max(tiles, 0);
    if (tiles == grid_margin_) return;
    grid_margin_ = tiles;
    if (grid_) {
        widen();
        grid_version_++;
    }
}

void Host::widen() {
    wide_grid_ = grid_;
    if (!grid_ || grid_margin_ == 0) return;
    auto wide = grids_.widen(core_, *grid_, snapshot_->map_group, snapshot_->map_num, grid_margin_);
    // A ROM read the widening couldn't make is the map data's, not the game's: keep the
    // game's buffer alone rather than stop the game.
    if (!core_.error().empty()) {
        core_.clear_error();
        return;
    }
    if (wide) wide_grid_ = std::make_shared<const MapGrid>(std::move(*wide));
}

FrameResult Host::step(std::optional<uint32_t> raw) {
    FrameResult r;
    if (raw) raw_keys = *raw;
    if (!error_.empty()) {
        r.snapshot = snapshot_;
        r.held = true;
        r.error = error_;
        return r;
    }
    auto prev = snapshot_;
    // Manual input in the overworld overrides a running intent and the ones queued after it.
    if (raw_keys != 0 && controller_.busy() && prev->mode == Mode::Overworld) controller_.cancel("user_input");
    uint32_t k = controller_.step(prev.get()) | raw_keys;
    core_.set_keys(k);
    core_.run_frame();
    r.held = refresh();
    if (!check_reads()) {
        r.snapshot = snapshot_;
        r.held = true;
        r.error = error_;
        r.keys = k;
        return r;
    }
    r.snapshot = snapshot_;
    r.events = diff(prev.get(), *snapshot_);
    r.finished = controller_.drain_finished();
    r.current = controller_.current();
    r.keys = k;
    return r;
}

const std::string& Host::reset(const std::string& reason) {
    cancel(reason);
    core_.clear_error();
    error_.clear();
    refresh(false);
    check_reads();
    if (!snapshot_) snapshot_ = std::make_shared<const Snapshot>();
    return error_;
}

}  // namespace emerald
