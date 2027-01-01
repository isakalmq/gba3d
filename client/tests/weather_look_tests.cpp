// How the 3D view shows the weather: the looks file, the light it makes and how it eases.
#include "doctest/doctest.h"

#include <fstream>
#include <sstream>
#include <string>

#include "weather_look.hpp"

using namespace emerald;
using namespace gba3d;

namespace {

const char* Looks = R"({
 "light": {
  "dark": {"sun": [1, 1, 1], "sun_energy": 0.5, "sky": [1, 1, 1]},
  "flash": {"sun": [1, 1, 1], "sun_energy": 1.5, "sky": [1, 1, 1]},
  "glare": {"sun": [1, 1, 0.5], "sun_energy": 2, "sky": [1, 1, 1]},
  "ash": {"sun": [1, 1, 1], "sun_energy": 0.8, "sky": [1, 1, 1]},
  "sand": {"sun": [1, 1, 1], "sun_energy": 0.6, "sky": [1, 1, 1]},
  "fog": {"sun": [1, 1, 1], "sun_energy": 0.5, "sky": [1, 1, 1]},
  "underwater": {"sun": [0.5, 1, 1], "sky": [1, 1, 1]}
 },
 "rain": {"speed": 10, "wind": -2},
 "downpour": {"speed": 20},
 "sand": {"speed": 1, "colour": [1, 0.9, 0.7]},
 "sand_swirls": {"amount": 5, "spin": 4},
 "fog_veil": {"opacity": 0.5, "length": 9},
 "bubbles": {"speed": -2}
})";

WeatherLooks looks() {
    std::string error;
    auto out = WeatherLooks::parse(Looks, error);
    REQUIRE_MESSAGE(out, error);
    return *out;
}

}  // namespace

TEST_CASE("weather looks: a downpour falls like rain but for what it says") {
    const WeatherLooks l = looks();
    CHECK(l.rain.speed == 10);
    CHECK(l.downpour.speed == 20);
    CHECK(l.downpour.wind == -2);
}

TEST_CASE("weather looks: a file that isn't right is refused") {
    std::string error;
    CHECK_FALSE(WeatherLooks::parse("not JSON", error));
    CHECK_FALSE(WeatherLooks::parse(R"({"light": {"dark": {"sun": [1, 1]}}})", error));
    CHECK(error == "light: dark isn't one");
}

TEST_CASE("weather looks: the light goes with how far the weather has come in") {
    const WeatherLooks l = looks();
    Weather w;
    CHECK(l.light(w).sun_energy == 1);
    w.kind = WeatherKind::Rain, w.dark = 0.5f;
    CHECK(l.light(w).sun_energy == doctest::Approx(0.75f));
    w.dark = 1, w.flash = 1;   // a bolt lights up the dark
    CHECK(l.light(w).sun_energy == doctest::Approx(1.5f));
    w = {};
    w.kind = WeatherKind::Drought, w.glare = 1;
    CHECK(l.light(w).sun_energy == doctest::Approx(2));
    CHECK(l.light(w).sun[2] == doctest::Approx(0.5f));
}

TEST_CASE("weather eases in, but shows another map's as it is") {
    WeatherEase ease;
    Weather rain;
    rain.kind = WeatherKind::Downpour, rain.rain = 1, rain.dark = 1;
    CHECK(ease.update(rain, 0.016f).dark == 1);

    // it stops: the last drops still fall as a downpour's
    Weather sun;
    Weather now = ease.update(sun, 0.1f);
    CHECK(now.rain > 0);
    CHECK(now.rain < 1);
    CHECK(now.kind == WeatherKind::Downpour);
    for (int i = 0; i < 100; i++) now = ease.update(sun, 0.1f);
    CHECK(now.rain == 0);
    CHECK(now.dark == 0);
    CHECK(now.kind == WeatherKind::None);

    ease.reset();
    CHECK(ease.update(rain, 0.016f).rain == 1);
}

TEST_CASE("a lightning bolt comes quickly and goes slowly") {
    WeatherEase ease;
    Weather storm = full_weather(WeatherKind::Thunderstorm, 0);
    CHECK(storm.flash == 0);
    ease.update(storm, 0.016f);
    storm.flash = 1;
    const float up = ease.update(storm, 0.05f).flash;
    storm.flash = 0;
    const float down = up - ease.update(storm, 0.05f).flash;
    CHECK(up > 0.5f);
    CHECK(down < 0.5f * up);
}

TEST_CASE("ash and sand turn the light as they come in, and keep their kind until they are gone") {
    const WeatherLooks l = looks();
    CHECK(l.sand_grains.other_colour == l.sand_grains.colour);   // unless it says otherwise
    CHECK(l.sand_swirls.amount == 5);
    CHECK(l.sand_swirls.spin == 4);
    Weather w;
    w.kind = WeatherKind::Ash, w.haze = 0.5f;
    CHECK(l.light(w).sun_energy == doctest::Approx(0.9f));
    w.kind = WeatherKind::Sandstorm, w.haze = 1;
    CHECK(l.light(w).sun_energy == doctest::Approx(0.6f));

    WeatherEase ease;
    ease.update(w, 0.016f);
    Weather now = ease.update({}, 0.1f);
    CHECK(now.kind == WeatherKind::Sandstorm);
    CHECK(now.haze > 0);
    for (int i = 0; i < 100; i++) now = ease.update({}, 0.1f);
    CHECK(now.kind == WeatherKind::None);
}

TEST_CASE("fog and the water's haze turn the light and have their own veils") {
    const WeatherLooks l = looks();
    CHECK(l.fog_veil.opacity == 0.5f);
    CHECK(l.fog_veil.length == 9);
    CHECK(l.water_veil.opacity == 0);   // none unless the file says so
    CHECK(l.bubbles.speed == -2);       // up
    CHECK(l.light(full_weather(WeatherKind::Fog, 0)).sun_energy == doctest::Approx(0.5f));
    CHECK(l.light(full_weather(WeatherKind::Underwater, 0)).sun[0] == doctest::Approx(0.5f));
}
