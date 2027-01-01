#include "weather_look.hpp"

#include <algorithm>
#include <cmath>

#include "decode.hpp"

using namespace emerald;
using emerald::decode::Json;
using emerald::decode::optional;
using emerald::decode::required;

namespace gba3d {

namespace {

float mix(float a, float b, float t) { return a + (b - a) * t; }

struct File : WeatherLooks {
    Json downpour_file = Json::object();   // like rain but for what it says
};
constexpr auto fields(Tag<File>) {
    using F = File;
    return std::tuple{required("light", &F::lights),
                      optional("rain", &F::rain),
                      optional("downpour", &F::downpour_file),
                      optional("ash", &F::ash_flakes),
                      optional("sand", &F::sand_grains),
                      optional("bubbles", &F::bubbles),
                      optional("sand_swirls", &F::sand_swirls),
                      optional("sand_veil", &F::sand_veil),
                      optional("fog_veil", &F::fog_veil),
                      optional("water_veil", &F::water_veil)};
}

}  // namespace

constexpr auto fields(Tag<LightTint>) {
    using L = LightTint;
    return std::tuple{required("sun", &L::sun),
                      required("sky", &L::sky),
                      optional("sun_energy", &L::sun_energy),
                      optional("sky_energy", &L::sky_energy),
                      optional("shadow", &L::shadow),
                      optional("shadow_blur", &L::shadow_blur)};
}
constexpr auto fields(Tag<WeatherLooks::Lights>) {
    using L = WeatherLooks::Lights;
    return std::tuple{required("dark", &L::dark),
                      required("flash", &L::flash),
                      required("glare", &L::glare),
                      required("ash", &L::ash),
                      required("sand", &L::sand),
                      required("fog", &L::fog),
                      required("underwater", &L::underwater)};
}
/// What falls through the air, and its own fields.
constexpr auto air(auto... own) {
    using A = AirLook;
    return std::tuple{own...,
                      optional("speed", &A::speed),
                      optional("wind", &A::wind),
                      optional("drift", &A::drift),
                      optional("length", &A::length),
                      optional("width", &A::width),
                      optional("opacity", &A::opacity),
                      optional("amount", &A::amount),
                      optional("height", &A::height),
                      optional("colour", &A::colour),
                      optional("other_colour", &A::other_colour)};
}
constexpr auto fields(Tag<AirLook>) { return air(); }
constexpr auto fields(Tag<RainLook>) { return air(optional("landings", &RainLook::landings)); }
constexpr auto fields(Tag<SwirlLook>) {
    using S = SwirlLook;
    return std::tuple{optional("amount", &S::amount), optional("size", &S::size),   optional("seconds", &S::seconds),
                      optional("spin", &S::spin),     optional("wind", &S::wind),   optional("drift", &S::drift),
                      optional("length", &S::length), optional("width", &S::width), optional("opacity", &S::opacity)};
}
constexpr auto fields(Tag<VeilLook>) {
    using V = VeilLook;
    return std::tuple{
        optional("colour", &V::colour),   optional("opacity", &V::opacity), optional("wind", &V::wind),
        optional("drift", &V::drift),     optional("length", &V::length),   optional("breadth", &V::breadth),
        optional("between", &V::between), optional("near", &V::near),       optional("from", &V::from),
        optional("to", &V::to),           optional("lift", &V::lift)};
}
const char* invalid(const AirLook& a) { return a.height <= 0 || a.amount < 0 ? "has no air to fill" : nullptr; }
const char* invalid(const RainLook& r) {
    return r.landings < 0 ? "lands less than never" : invalid(static_cast<const AirLook&>(r));
}
const char* invalid(const SwirlLook& s) { return s.amount < 0 || s.seconds <= 0 ? "is never there" : nullptr; }
const char* invalid(const VeilLook& v) { return v.length < 0.1f || v.breadth < 0.1f ? "has banks too small" : nullptr; }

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
    auto file = emerald::decode::parse<File>(json, error);
    if (!file) return std::nullopt;
    file->downpour = file->rain;
    emerald::decode::Reader reader;
    reader.read(file->downpour_file, file->downpour, {nullptr, "downpour"});
    error = reader.error;
    for (const AirLook* air :
         std::array<const AirLook*, 4>{&file->rain, &file->downpour, &file->ash_flakes, &file->sand_grains})
        if (air->speed <= 0) error = "what is in the air falls the wrong way";
    return error.empty() ? std::optional<WeatherLooks>(*file) : std::nullopt;
}

LightTint WeatherLooks::light(const Weather& weather) const {
    LightTint out = mix(LightTint{}, lights.dark, weather.dark);
    out = mix(out, lights.flash, weather.flash);
    out = mix(out, lights.glare, weather.glare);
    switch (weather.kind) {
        case WeatherKind::Ash: return mix(out, lights.ash, weather.haze);
        case WeatherKind::Sandstorm: return mix(out, lights.sand, weather.haze);
        case WeatherKind::Fog: return mix(out, lights.fog, weather.haze);
        case WeatherKind::Underwater: return mix(out, lights.underwater, weather.haze);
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
