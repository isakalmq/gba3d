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

/// What flies through the air: drops, flakes of ash or grains of sand, in tiles and seconds.
struct AirLook {
    float speed = 14;        // down (bubbles: below 0, up)
    float wind = -5.5f;      // east
    float drift = 0;         // south
    float length = 0.9f;     // of a streak (a flake is round: as wide as long)
    float width = 0.04f;
    float opacity = 0.5f;
    float amount = 500;      // in the air over the game's 15 by 10 tiles, when it is all the way in
    float height = 9;        // of the air they fill
    std::array<float, 3> colour{0.8f, 0.9f, 1};
    std::optional<std::array<float, 3>> other_colour;   // a third have it
};
struct RainLook : AirLook {
    /// How many drops land a second on each tile in the heaviest rain (Weather::rain is 1).
    float landings = 2.4f;
};

/// Whirls of grains that turn as they drift and widen, in tiles and seconds.
struct SwirlLook {
    float amount = 0;        // at once over the game's 15 by 10 tiles
    float size = 1.5f;       // how far out the grains get
    float seconds = 3;       // how long each lasts
    float spin = 5;          // radians a second
    float wind = 0, drift = 0;   // east and south
    float length = 0.3f, width = 0.05f;   // of a grain's streak
    float opacity = 1;
};

/// A thin veil of dust or fog over the picture, drifting in banks and thinner round the player. In tiles and seconds.
struct VeilLook {
    std::array<float, 3> colour{1, 1, 1};
    float opacity = 0;
    float wind = -1, drift = 0;         // east and south; the banks lie along it
    float length = 8, breadth = 2.4f;   // of a bank
    float between = 0.35f, near = 0.25f;   // how much there is between the banks, and round the player
    float from = 1.5f, to = 5;          // how far from the player it starts to thicken, and is as thick as it gets
    float lift = 0;                     // a second layer's height over the ground, which the banks seem deep by
};

struct WeatherLooks {
    /// The light of rain's dark, of a lightning bolt and of a drought, and that in ash, sand, fog and under water, all
    /// the way in.
    struct Lights {
        LightTint dark, flash, glare, ash, sand, fog, underwater;
    } lights;
    RainLook rain;
    AirLook downpour, ash_flakes, sand_grains, bubbles;
    SwirlLook sand_swirls; // in the grains' colours
    VeilLook sand_veil, fog_veil, water_veil;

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

} // namespace gba3d
