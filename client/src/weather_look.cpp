#include "weather_look.hpp"

#include <algorithm>
#include <cmath>

#include "json_read.hpp"

using namespace emerald;

namespace gba3d {

namespace {

float mix(float a, float b, float t) { return a + (b - a) * t; }

/// j[key] over `out`; false if it isn't three numbers.
bool read_colour(const json_read::Json& j, const char* key, std::array<float, 3>& out) {
    auto v = json_read::numbers(j, key);
    if (v.size() != 3) return false;
    std::copy(v.begin(), v.end(), out.begin());
    return true;
}

/// A light's numbers over `out`'s; false if there is no such light or a colour isn't three numbers.
bool read_tint(const json_read::Json& root, const char* key, LightTint& out) {
    const auto& j = json_read::field(json_read::object(root, "light"), key);
    if (!j.is_object()) return false;
    if (!read_colour(j, "sun", out.sun) || !read_colour(j, "sky", out.sky)) return false;
    out.sun_energy = json_read::number(j, "sun_energy", 1);
    out.sky_energy = json_read::number(j, "sky_energy", 1);
    out.shadow = json_read::number(j, "shadow", 1);
    out.shadow_blur = json_read::number(j, "shadow_blur", 1);
    return true;
}

AirLook read_air(const json_read::Json& j, AirLook out) {
    out.speed = json_read::number(j, "speed", out.speed);
    out.wind = json_read::number(j, "wind", out.wind);
    out.length = json_read::number(j, "length", out.length);
    out.drift = json_read::number(j, "drift", out.drift);
    out.width = json_read::number(j, "width", out.width);
    out.opacity = json_read::number(j, "opacity", out.opacity);
    out.amount = std::max(0.f, json_read::number(j, "amount", out.amount));
    out.height = json_read::number(j, "height", out.height);
    if (read_colour(j, "colour", out.colour)) out.other_colour = out.colour;
    read_colour(j, "other_colour", out.other_colour);
    return out;
}

VeilLook read_veil(const json_read::Json& j) {
    VeilLook v;
    read_colour(j, "colour", v.colour);
    for (auto [name, number] :
         {std::pair{"opacity", &v.opacity}, std::pair{"wind", &v.wind}, std::pair{"drift", &v.drift},
          std::pair{"length", &v.length}, std::pair{"breadth", &v.breadth}, std::pair{"between", &v.between},
          std::pair{"near", &v.near}, std::pair{"from", &v.from}, std::pair{"to", &v.to}, std::pair{"lift", &v.lift}})
        *number = json_read::number(j, name, *number);
    v.length = std::max(0.1f, v.length), v.breadth = std::max(0.1f, v.breadth);
    return v;
}

}  // namespace

LightTint mix(const LightTint& a, const LightTint& b, float t) {
    LightTint out;
    for (size_t i = 0; i < 3; i++) out.sun[i] = mix(a.sun[i], b.sun[i], t), out.sky[i] = mix(a.sky[i], b.sky[i], t);
    out.sun_energy = mix(a.sun_energy, b.sun_energy, t);
    out.sky_energy = mix(a.sky_energy, b.sky_energy, t);
    out.shadow = mix(a.shadow, b.shadow, t);
    out.shadow_blur = mix(a.shadow_blur, b.shadow_blur, t);
    return out;
}

std::optional<WeatherLooks> WeatherLooks::parse(std::string_view json, std::string& error) {
    const auto root = json_read::parse(json);
    WeatherLooks out;
    for (auto [name, tint] : {std::pair{"dark", &out.dark}, std::pair{"flash", &out.flash},
                              std::pair{"glare", &out.glare}, std::pair{"ash", &out.ash}, std::pair{"sand", &out.sand},
                              std::pair{"fog", &out.fog}, std::pair{"underwater", &out.underwater}})
        if (!read_tint(root, name, *tint)) return error = std::string("light: ") + name + " isn't one", std::nullopt;
    const auto& rain = json_read::object(root, "rain");
    out.rain = read_air(rain, out.rain);
    out.downpour = read_air(json_read::object(root, "downpour"), out.rain);
    out.ash_flakes = read_air(json_read::object(root, "ash"), out.ash_flakes);
    out.sand_grains = read_air(json_read::object(root, "sand"), out.sand_grains);
    const auto& swirls = json_read::object(root, "sand_swirls");
    SwirlLook& s = out.sand_swirls;
    for (auto [name, number] :
         {std::pair{"amount", &s.amount}, std::pair{"size", &s.size}, std::pair{"seconds", &s.seconds},
          std::pair{"spin", &s.spin}, std::pair{"wind", &s.wind}, std::pair{"drift", &s.drift},
          std::pair{"length", &s.length}, std::pair{"width", &s.width}, std::pair{"opacity", &s.opacity}})
        *number = json_read::number(swirls, name, *number);
    if (s.amount < 0 || s.seconds <= 0) return error = "sand_swirls: never there", std::nullopt;
    out.sand_veil = read_veil(json_read::object(root, "sand_veil"));
    out.fog_veil = read_veil(json_read::object(root, "fog_veil"));
    out.water_veil = read_veil(json_read::object(root, "water_veil"));
    out.bubbles = read_air(json_read::object(root, "bubbles"), out.bubbles);
    if (out.bubbles.height <= 0) return error = "bubbles: nowhere to rise", std::nullopt;
    out.landings = json_read::number(rain, "landings", out.landings);
    for (const AirLook* air : {&out.rain, &out.downpour, &out.ash_flakes, &out.sand_grains})
        if (air->speed <= 0 || air->height <= 0) return error = "the air: falls the wrong way", std::nullopt;
    if (out.landings < 0) return error = "rain: lands less than never", std::nullopt;
    return out;
}

LightTint WeatherLooks::light(const Weather& weather) const {
    LightTint out = mix(LightTint{}, dark, weather.dark);
    out = mix(out, flash, weather.flash);
    out = mix(out, glare, weather.glare);
    switch (weather.kind) {
        case WeatherKind::Ash: return mix(out, ash, weather.haze);
        case WeatherKind::Sandstorm: return mix(out, sand, weather.haze);
        case WeatherKind::Fog: return mix(out, fog, weather.haze);
        case WeatherKind::Underwater: return mix(out, underwater, weather.haze);
        default: return out;
    }
}

Weather full_weather(WeatherKind kind, double seconds) {
    Weather w;
    w.kind = kind;
    switch (kind) {
        case WeatherKind::Rain: w.rain = 0.4f; break;
        case WeatherKind::Thunderstorm: w.rain = 0.65f; break;
        case WeatherKind::Downpour: w.rain = 1; break;
        case WeatherKind::Drought: w.glare = 1; return w;
        case WeatherKind::Ash:
        case WeatherKind::Sandstorm:
        case WeatherKind::Fog:
        case WeatherKind::Underwater: w.haze = 1; return w;
        case WeatherKind::Shade: break;
        default: return w;
    }
    w.dark = 1;
    // a storm's bolts: one every few seconds
    constexpr double Between = 6, Bolt = 0.13;
    if (kind != WeatherKind::Rain && kind != WeatherKind::Shade && std::fmod(seconds, Between) > Between - Bolt)
        w.flash = 1;
    return w;
}

const Weather& WeatherEase::update(const Weather& to, float delta) {
    if (fresh_) {
        fresh_ = false;
        return now_ = to;
    }
    auto toward = [&](float& now, float target, float seconds) {
        now += (target - now) * (1 - std::exp(-delta / seconds));
        if (std::abs(target - now) < 0.002f) now = target;
    };
    // what is in the air keeps its kind until the last of it has gone
    if (to.rain > 0 || to.haze > 0 || (now_.rain <= 0 && now_.haze <= 0)) now_.kind = to.kind;
    toward(now_.rain, to.rain, 0.4f);
    toward(now_.haze, to.haze, 0.3f);
    toward(now_.dark, to.dark, 0.3f);
    toward(now_.glare, to.glare, 0.3f);
    toward(now_.flash, to.flash, to.flash > now_.flash ? 0.03f : 0.35f);
    return now_;
}

}  // namespace gba3d
