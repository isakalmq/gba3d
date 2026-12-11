#include "host.hpp"

#include <stdexcept>

namespace emerald {

Host::Host(Core& core, const Data& data, bool check_rom) : core_(core), data_(data), grids_(data) {
    if (check_rom) {
        auto raw = core.bytes(data.symbol("RomHeaderGameCode"), 4);
        std::string code(raw.begin(), raw.end());
        if (code != data.game_code)
            throw std::runtime_error("ROM game code is '" + code + "'; this needs Pokémon Emerald (US), game code " +
                                     data.game_code);
    }
    refresh(false);
}

bool Host::refresh(bool continued) {
    // A long piece of work, like loading the next map when the player walks across a
    // connection, runs over the end of the frame and leaves memory half updated (new map id,
    // objects not moved yet, map buffer half filled). Keep the last snapshot then.
    if (frame_finished(core_, data_)) unfinished_ = 0;
    else if (continued && ++unfinished_ <= MaxUnfinishedFrames) {
        auto held = std::make_shared<Snapshot>(*snapshot_);
        held->frame = core_.frame();
        held->map_shift.reset();
        snapshot_ = std::move(held);
        return true;
    }
    snapshot_ = std::make_shared<const Snapshot>(read_snapshot(core_, data_, core_.frame(), continued ? snapshot_.get() : nullptr));
    // Whenever the map is loaded, not only when the player can act: after a warp the new map
    // fades in and the player walks out of the door with controls locked (TRANSITION), and the
    // views must already show the new map then.
    if (snapshot_->map_loaded)
        if (auto g = grids_.read(core_)) {
            if (!grid_ || grid_->width != g->width || grid_->height != g->height || grid_->blocks != g->blocks ||
                grid_->connections != g->connections) {
                grid_ = std::make_shared<const MapGrid>(std::move(*g));
                grid_version_++;
            }
        }
    return false;
}

FrameResult Host::step(std::optional<uint32_t> raw) {
    if (raw) raw_keys = *raw;
    auto prev = snapshot_;
    // Manual input in the overworld overrides a running intent.
    if (raw_keys != 0 && controller_.current() && prev->mode == Mode::Overworld) controller_.cancel("user_input");
    uint32_t k = controller_.step(prev.get()) | raw_keys;
    core_.set_keys(k);
    core_.run_frame();
    FrameResult r;
    r.held = refresh();
    r.snapshot = snapshot_;
    r.events = diff(prev.get(), *snapshot_);
    r.finished = controller_.drain_finished();
    r.current = controller_.current();
    r.keys = k;
    return r;
}

void Host::reset(const std::string& reason) {
    cancel(reason);
    refresh(false);
}

}  // namespace emerald
