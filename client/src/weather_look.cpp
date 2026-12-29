#include "weather_look.hpp"

#include <algorithm>
#include <cmath>

#include "json_read.hpp"

using namespace emerald;

namespace gba3d {

namespace {

float mix(float a, float b, float t) { return a + (b - a) * t; }

/// A light's numbers over `out`'s; false if there is no such light or a colour isn't three numbers.
bool read_tint(const json_read::Json& root, const char* key, LightTint& out) {
    const auto& j = json_read::field(json_read::object(root, "light"), key);
    if (!j.is_object()) return false;
    for (auto [name, colour] : {std::pair{"sun", &out.sun}, std::pair{"sky", &out.sky}}) {
        auto v = json_read::numbers(j, name);
        if (v.size() != 3) return false;
        std::copy(v.begin(), v.end(), colour->begin());
    }
    out.sun_energy = json_read::number(j, "sun_energy", 1);
    out.sky_energy = json_read::number(j, "sky_energy", 1);
    out.shadow = json_read::number(j, "shadow", 1);
    out.shadow_blur = json_read::number(j, "shadow_blur", 1);
    return true;
}

RainLook read_rain(const json_read::Json& j, RainLook out) {
    out.speed = json_read::number(j, "speed", out.speed);
    out.wind = json_read::number(j, "wind", out.wind);
    out.length = json_read::number(j, "length", out.length);
    out.opacity = json_read::number(j, "opacity", out.opacity);
    return out;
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
    for (auto [name, tint] : {std::pair{"dark", &out.dark}, std::pair{"storm", &out.storm},
                              std::pair{"flash", &out.flash}, std::pair{"glare", &out.glare}})
        if (!read_tint(root, name, *tint)) return error = std::string("light: ") + name + " isn't one", std::nullopt;
    const auto& rain = json_read::object(root, "rain");
    out.rain = read_rain(rain, out.rain);
    out.downpour = read_rain(json_read::object(root, "downpour"), out.rain);
    out.drops = json_read::number(rain, "drops", out.drops);
    out.landings = json_read::number(rain, "landings", out.landings);
    if (out.rain.speed <= 0 || out.downpour.speed <= 0 || out.drops < 0 || out.landings < 0)
        return error = "rain: falls the wrong way", std::nullopt;
    return out;
}

LightTint WeatherLooks::light(const Weather& weather) const {
    // plain rain is under StormFrom, a thunderstorm over StormFull: between them it goes over smoothly
    constexpr float StormFrom = 0.45f, StormFull = 0.65f;
    const float heavy = std::clamp((weather.rain - StormFrom) / (StormFull - StormFrom), 0.f, 1.f);
    LightTint out = mix(LightTint{}, mix(dark, storm, heavy), weather.dark);
    out = mix(out, flash, weather.flash);
    return mix(out, glare, weather.glare);
}

Weather full_weather(WeatherKind kind, double seconds) {
    Weather w;
    w.kind = kind;
    switch (kind) {
        case WeatherKind::Rain: w.rain = 0.4f; break;
        case WeatherKind::Thunderstorm: w.rain = 0.65f; break;
        case WeatherKind::Downpour: w.rain = 1; break;
        case WeatherKind::Drought: w.glare = 1; return w;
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
    // the drops keep their kind's fall until the last has gone
    if (to.rain > 0 || now_.rain <= 0) now_.kind = to.kind;
    toward(now_.rain, to.rain, 0.4f);
    toward(now_.dark, to.dark, 0.3f);
    toward(now_.glare, to.glare, 0.3f);
    toward(now_.flash, to.flash, to.flash > now_.flash ? 0.03f : 0.35f);
    return now_;
}

}  // namespace gba3d
