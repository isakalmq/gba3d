// The bursts of water, dust and leaves: when each begins and what flies from it (bursts.hpp, particle_look.hpp).
#include <cmath>
#include <fstream>
#include <sstream>
#include <string>

#include "bursts.hpp"
#include "doctest/doctest.h"
#include "particle_look.hpp"

using namespace emerald;
using namespace gba3d;

namespace {

FieldEffect effect(EffectKind kind, int sprite, float x, int step = 0) { return {kind, sprite, x, 5, step}; }

ParticleLooks looks(const std::string& sprays) {
    std::string error;
    auto out = ParticleLooks::parse(R"({"effects": {"wading": )" + sprays + "}}", error);
    REQUIRE_MESSAGE(out, error);
    return *out;
}

std::vector<Particle> flying(const ParticleLooks& looks, float seconds, int step = 0, uint32_t seed = 7) {
    std::vector<Particle> out;
    looks.add({EffectKind::Wading, step, 0, 0, 0, seed}, seconds, out);
    return out;
}

}  // namespace

TEST_CASE("a burst begins with its effect and with each step of its animation") {
    Bursts b;
    b.update({effect(EffectKind::Wading, 3, 1)}, 100);
    b.update({effect(EffectKind::Wading, 3, 1.1f)}, 101);   // the same one, moving along
    REQUIRE(b.all().size() == 1);
    b.update({effect(EffectKind::Wading, 3, 1.2f, 1)}, 102);
    REQUIRE(b.all().size() == 2);
    CHECK(b.all()[1].step == 1);
    CHECK(b.all()[1].x == 1.2f);
    CHECK(b.all()[1].start == 102);
    CHECK(b.all()[0].seed != b.all()[1].seed);
    // the sprite is another effect's now: of another kind, or elsewhere
    b.update({effect(EffectKind::Ash, 3, 1.2f)}, 103);
    b.update({effect(EffectKind::Ash, 3, 2.2f)}, 104);
    CHECK(b.all().size() == 4);
    // it goes on without the sprite, for a while
    b.update({}, 105);
    CHECK(b.all().size() == 4);
    b.update({}, 104 + Bursts::Life);
    CHECK(b.all().size() == 1);
    b.update({}, 105 + Bursts::Life);
    CHECK(b.all().empty());
}

TEST_CASE("an effect found halfway through doesn't burst") {
    Bursts b;
    b.update({effect(EffectKind::TallGrass, 3, 1, 4)}, 100);
    b.update({effect(EffectKind::TallGrass, 3, 1, 4)}, 101);
    CHECK(b.all().empty());
}

TEST_CASE("bursts move with the map's coordinates") {
    Bursts b;
    b.update({effect(EffectKind::Ash, 3, 1)}, 100);
    b.shift({20, -3});
    b.update({effect(EffectKind::Ash, 3, 21)}, 101);   // the y given here stays 5, 3 away from where it went
    CHECK(b.all()[0].x == 21);
    CHECK(b.all()[0].y == 2);
}

TEST_CASE("particles follow from the burst and its age alone") {
    const auto l =
        looks(R"([{"shape": "leaf", "count": 5, "out": 1, "up": 1, "size": 0.1, "life": 1, "colour": [1, 1, 1]}])");
    const auto a = flying(l, 0.3f), again = flying(l, 0.3f), other = flying(l, 0.3f, 0, 8);
    REQUIRE(a.size() == 5);
    for (size_t i = 0; i < a.size(); i++) CHECK(a[i].x == again[i].x);
    CHECK(a[0].x != other[0].x);
    CHECK(flying(l, 1.3f).empty());   // 1.2 lives at most
    CHECK(flying(l, -0.1f).empty());
}

TEST_CASE("drops are gone when they are down, leaves lie there") {
    // up 1 and a pull of 10: down again after 0.2 s, give or take a third
    auto of = [](const std::string& shape) {
        return looks(R"([{"shape": ")" + shape +
                     R"(", "count": 20, "up": 1, "fall": 10, "size": 0.1, "life": 1, "colour": [1, 1, 1]}])");
    };
    CHECK(flying(of("droplet"), 0.1f).size() == 20);
    CHECK(flying(of("droplet"), 0.3f).empty());
    const auto leaves = flying(of("leaf"), 0.3f);
    CHECK(leaves.size() == 20);
    for (const Particle& p : leaves) CHECK(p.y == 0);
}

TEST_CASE("a spray flies at its step, and again if it says so") {
    const std::string rest = R"("size": 0.1, "life": 1, "colour": [1, 1, 1]}])";
    const auto once = looks(R"([{"shape": "puff", "count": 2, "step": 1, )" + rest);
    CHECK(flying(once, 0.5f, 0).empty());
    CHECK(flying(once, 0.5f, 1).size() == 2);
    CHECK(flying(once, 0.5f, 3).empty());
    const auto often = looks(R"([{"shape": "puff", "count": 2, "every": 2, )" + rest);
    for (int step = 0; step < 6; step++) CHECK(flying(often, 0.5f, step).size() == (step % 2 ? 0 : 2));
}

TEST_CASE("the looks file says something for every effect") {
    std::ifstream in(std::string(GBA3D_ROOT) + "/godot/assets/particles/looks.json");
    std::stringstream text;
    text << in.rdbuf();
    std::string error;
    const auto l = ParticleLooks::parse(text.str(), error);
    REQUIRE_MESSAGE(l, error);
    for (size_t i = 0; i < names(Tag<EffectKind>{}).size(); i++) CHECK(l->effects.contains(static_cast<EffectKind>(i)));
}
