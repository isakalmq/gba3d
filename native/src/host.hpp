// The frame-locked host loop: raw keys + intents -> one emulated frame -> snapshot -> events.
// The client calls step() and the emulator advances by exactly one frame; holding the game
// (e.g. for a 3D door animation) is simply not calling step(). Snapshots are only taken from
// frames the game finished: when its work runs over the end of a frame (a map load), the last
// snapshot stands until it has caught up.
#pragma once

#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "controller.hpp"
#include "events.hpp"
#include "map_grid.hpp"
#include "snapshot.hpp"

namespace emerald {

struct FrameResult {
    std::shared_ptr<const Snapshot> snapshot;
    /// The snapshot is the last one held over (the game didn't finish its frame).
    bool held = false;
    std::vector<GameEvent> events;
    std::vector<std::shared_ptr<Intent>> finished;
    const Intent* current = nullptr;
    uint32_t keys = 0;
    /// Why the game can't go on (a read the bridge couldn't make), or empty. Once set, the
    /// snapshot is the last good one and the host steps no further.
    std::string error;
};

class Host {
public:
    /// Frames in a row the game may leave unfinished before snapshots are taken anyway, so a
    /// game that never looks finished can't freeze the client.
    static constexpr int MaxUnfinishedFrames = 30;

    /// Over a core it doesn't own. With check_rom, the ROM's game code must be the data's.
    /// Doesn't throw: check error() before stepping.
    Host(Core& core, const Data& data, bool check_rom = true);

    /// Why the game can't go on: the wrong game, a memory region the emulator lacks, or a
    /// read the bridge couldn't make. Empty while all is well. Nothing in the host throws (the
    /// web build can't catch exceptions), so this is how it stops.
    const std::string& error() const { return error_; }

    Core& core() { return core_; }
    const Data& data() const { return data_; }
    Controller& controller() { return controller_; }
    const std::shared_ptr<const Snapshot>& snapshot() const { return snapshot_; }
    const std::shared_ptr<const MapGrid>& grid() const { return grid_; }
    /// Incremented whenever the grid is replaced with different contents (for views that build meshes).
    int grid_version() const { return grid_version_; }
    /// Passthrough buttons from the client (DIRECT/SCREEN modes, manual play).
    uint32_t raw_keys = 0;

    std::shared_ptr<Intent> submit(Intent intent, bool replace = true) { return controller_.submit(std::move(intent), replace); }
    void cancel(const std::string& reason = "cancelled") { controller_.cancel(reason); }

    /// One frame. After an error, nothing: the result carries the error and the last snapshot.
    FrameResult step(std::optional<uint32_t> raw = std::nullopt);

    /// After the game's state was replaced (a savestate loaded): cancel what runs and read
    /// the game afresh. A state that reads well clears an earlier error. Returns error().
    const std::string& reset(const std::string& reason = "state_loaded");

private:
    /// continued: the game ran on from the current snapshot (a frame), rather than starting
    /// fresh. Returns whether the last snapshot was held over.
    bool refresh(bool continued = true);
    /// Take the core's read error, if any, as the host's.
    bool check_reads();

    Core& core_;
    const Data& data_;
    Controller controller_;
    GridReader grids_;
    std::shared_ptr<const Snapshot> snapshot_;
    std::shared_ptr<const MapGrid> grid_;
    int grid_version_ = 0;
    int unfinished_ = 0;
    std::string error_;
};

}  // namespace emerald
