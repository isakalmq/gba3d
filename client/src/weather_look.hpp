// How the 3D view shows the game's weather (assets/weather/looks.json, for any game): how it turns
// the light, and how its rain falls. No Godot in here.
#pragma once

#include <array>
#include <optional>
#include <string>
#include <string_view>

#include "snapshot.hpp"

namespace gba3d {

/// What the weather multiplies the view's light by; 1 leaves it.
struct LightTint {
    std::array<float, 3> sun{1, 1, 1}, sky{1, 1, 1};
    float sun_energy = 1, sky_energy = 1;
    float shadow = 1, shadow_blur = 1;   // how dark the shadows are, how soft
};
/// `t` of the way from one to the other.
LightTint mix(const LightTint& a, const LightTint& b, float t);

/// How drops fall, in tiles and seconds.
struct RainLook {
    float speed = 14;         // down
    float wind = -5.5f;       // east
    float length = 0.9f;      // of a streak
    float opacity = 0.5f;
};

struct WeatherLooks {
    /// The light of rain's dark, of the darker one under a storm's clouds, of a lightning bolt and of a
    /// drought, all the way in.
    LightTint dark, storm, flash, glare;
    RainLook rain, downpour;
    /// The heaviest rain (Weather::rain is 1): the drops in the air over the game's 15 by 10 tiles, and
    /// how many land a second on each tile.
    float drops = 500, landings = 2.4f;

    /// Parse looks.json's text; nothing, and `error` says why, if it isn't right.
    static std::optional<WeatherLooks> parse(std::string_view json, std::string& error);

    LightTint light(const emerald::Weather& weather) const;
};

/// A kind of weather all the way in, `seconds` after it began, as the game would tell it: for the debug mode.
emerald::Weather full_weather(emerald::WeatherKind kind, double seconds);

/// The weather as the view shows it: a little behind the game's, whose colours change in steps. It
/// comes up on a lightning bolt quickly and lets go of it slowly, so the bolts don't flicker.
class WeatherEase {
public:
    const emerald::Weather& update(const emerald::Weather& to, float delta);
    /// Show the next one as it is (another map).
    void reset() { fresh_ = true; }

private:
    emerald::Weather now_;
    bool fresh_ = true;
};

}  // namespace gba3d
