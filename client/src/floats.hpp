// How what floats on the water and gives under people (ObjectType::buoyancy: Pacifidlog's
// logs) moves: each log is a body on a damped spring that the player's weight pushes down
// where they stand, so it sinks and tilts under a step, and rises and bobs once it is left.
// At rest it rocks a little on the swell. The game itself only swaps metatiles (afloat, awash,
// sunk). This is purely visual, part of Presentation, and runs on the game's frames.
#pragma once

#include <cstdint>
#include <optional>
#include <string>
#include <vector>

#include "game.hpp"
#include "map_grid.hpp"
#include "objects.hpp"

namespace gba3d {

/// Something afloat on tiles (x, y) to (x + width - 1, y + height - 1), map coordinates: one or
/// more logs side by side, lying along its longer side.
struct FloatingBody {
    int x = 0, y = 0, width = 1, height = 1;
    float rest = 0;   // how high its top is over the water with nobody on it, in tiles
    emerald::Buoyancy buoyancy;

    bool lies_east() const { return width > height; }
    bool covers(int tx, int ty) const { return tx >= x && ty >= y && tx < x + width && ty < y + height; }
    bool operator==(const FloatingBody&) const = default;
};

/// How a log lies: its top's height over the water in its middle, and how much higher it is for
/// each tile further east (or south, if it lies north to south).
struct FloatPose {
    float height = 0, slope = 0;
};

/// The floating bodies of a map.
std::vector<FloatingBody> floating_bodies(const emerald::MapGrid& grid, const emerald::Game& game,
                                          const std::string& map_name);

/// Whether the grids differ at most in metatiles that draw the same floating thing (the game
/// swaps them under a step), so that what was built for `a` is right for `b` too.
bool same_but_floats(const emerald::MapGrid& a, const emerald::MapGrid& b, const emerald::Game& game);

class Floats {
public:
    /// The bodies there are now. Those that were there already go on moving as they were; new
    /// ones start out settled, under whoever stands at (x, y) (tile coordinates, as tracks').
    void place(const std::vector<FloatingBody>& bodies, std::optional<std::pair<float, float>> at);
    void clear() { floating_.clear(); }
    /// One frame of the game goes by, with the player at (x, y), or nobody on anything.
    void step(std::optional<std::pair<float, float>> at);

    /// How log `log` of the body whose top-left tile is (x, y) lies, `ahead` frames (0 to 1) after
    /// the last step. Nothing if there is no such body.
    std::optional<FloatPose> pose(int x, int y, size_t log, float ahead) const;
    /// How high over the water people stand in the middle of tile (x, y); nothing if nothing floats there.
    std::optional<float> top(int x, int y, float ahead) const;

private:
    struct Log {
        float sunk = 0, sunk_speed = 0;     // how far its middle is below its rest, and per second
        float slope = 0, slope_speed = 0;
    };
    struct Floating {
        FloatingBody body;
        std::vector<Log> logs;
    };
    static FloatPose pose(const Floating& f, size_t log, double frames);

    std::vector<Floating> floating_;
    uint32_t frames_ = 0;   // for the swell
};

}  // namespace gba3d
