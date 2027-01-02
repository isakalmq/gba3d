#include "particle_look.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>

#include "decode.hpp"

using emerald::Tag;
using emerald::decode::optional;
using emerald::decode::required;

namespace gba3d {

namespace {

constexpr float FramesPerSecond = 60;

/// 0 to 1, always the same for the same numbers.
float random(uint32_t seed, uint32_t particle, uint32_t what) {
    uint32_t h = seed ^ (particle * 0x9E3779B1u) ^ (what * 0x85EBCA77u);
    h = (h ^ (h >> 15)) * 0x2C1B3C6Du;
    h = (h ^ (h >> 12)) * 0x297A2D39u;
    return static_cast<float>((h ^ (h >> 15)) >> 8) / static_cast<float>(1 << 24);
}

bool flies_at(const Spray& s, int step) {
    if (step == s.step) return true;
    return s.every > 0 && step > s.step && (step - s.step) % s.every == 0;
}

Particle particle(const Spray& s, uint32_t seed, uint32_t i, float seconds) {
    auto rnd = [&](uint32_t what) { return random(seed, i, what); };
    auto about = [&](uint32_t what, float by) { return 1 - by + 2 * by * rnd(what); };   // 1, give or take
    // spread round the middle evenly, each a little off
    float angle = 2 * std::numbers::pi_v<float> * (static_cast<float>(i) + rnd(0)) / static_cast<float>(s.count);
    const float east = std::cos(angle), south = std::sin(angle) * (1 - s.to_sides);
    const float life = s.life * about(1, 0.2f);
    const float age = seconds / life;
    Particle p;
    p.shape = s.shape;
    if (age >= 1) return p;
    // how long it would have flown without the air in its way
    const float flown = s.drag > 0 ? (1 - std::exp(-s.drag * seconds)) / s.drag : seconds;
    const float out = s.radius * about(2, 0.4f) + s.out * about(3, 0.6f) * flown;
    const float sway = s.sway * std::sin(7 * seconds * about(4, 0.3f) + 6.28f * rnd(5)) * age;
    p.x = east * out + sway;
    p.z = south * out;
    p.y = s.height * about(6, 0.3f) + s.up * about(7, 0.35f) * flown - s.fall * seconds * seconds / 2;
    // a drop is gone once it is down again; the rest come to lie there
    if (p.y < 0 && s.shape == ParticleShape::Droplet) return p;
    p.y = std::max(p.y, 0.f);
    p.size = s.size * about(8, 0.3f) * (1 + (s.grow - 1) * age);
    p.turn = s.shape == ParticleShape::Leaf ? 6.28f * rnd(9) + s.spin * seconds * (rnd(10) < 0.5f ? -1.f : 1.f) : 0;
    // puffs thin out all the way, a star flares up and goes, and the rest are there until just before the end
    const float shows = s.shape == ParticleShape::Puff   ? std::min(1.f, age * 8) * (1 - age)
                        : s.shape == ParticleShape::Star ? std::sin(std::numbers::pi_v<float> * age)
                                                         : std::min(1.f, (1 - age) * 3.5f);
    p.opacity = s.opacity * shows;
    p.colour = s.other_colour && rnd(11) < 1 / 3.f ? *s.other_colour : s.colour;
    return p;
}

}  // namespace

constexpr auto fields(Tag<Spray>) {
    using S = Spray;
    return std::tuple{required("shape", &S::shape),
                      required("count", &S::count),
                      optional("step", &S::step),
                      optional("every", &S::every),
                      optional("radius", &S::radius),
                      optional("height", &S::height),
                      optional("out", &S::out),
                      optional("up", &S::up),
                      optional("fall", &S::fall),
                      optional("drag", &S::drag),
                      optional("to_sides", &S::to_sides),
                      optional("sway", &S::sway),
                      optional("spin", &S::spin),
                      required("size", &S::size),
                      optional("grow", &S::grow),
                      required("life", &S::life),
                      optional("opacity", &S::opacity),
                      required("colour", &S::colour),
                      optional("other_colour", &S::other_colour)};
}
const char* invalid(const Spray& s) {
    if (s.count < 1 || s.size <= 0 || s.life <= 0) return "has nothing to show";
    return s.life * 1.2f * FramesPerSecond > static_cast<float>(Bursts::Life) ? "lasts longer than a burst is kept"
                                                                              : nullptr;
}
constexpr auto fields(Tag<ParticleLooks>) { return std::tuple{required("effects", &ParticleLooks::effects)}; }

std::optional<ParticleLooks> ParticleLooks::parse(std::string_view json, std::string& error) {
    return emerald::decode::parse<ParticleLooks>(json, error);
}

void ParticleLooks::add(const Burst& burst, float seconds, std::vector<Particle>& to) const {
    const auto look = effects.find(burst.kind);
    if (look == effects.end() || seconds < 0) return;
    uint32_t seed = burst.seed;
    for (const Spray& s : look->second) {
        seed += 977;
        if (!flies_at(s, burst.step)) continue;
        for (uint32_t i = 0; i < static_cast<uint32_t>(s.count); i++)
            if (Particle p = particle(s, seed, i, seconds); p.opacity > 0) to.push_back(p);
    }
}

}  // namespace gba3d
