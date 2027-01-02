// What flies from each kind of burst (assets/particles/looks.json, for any game), and where each particle is at a
// moment. It follows from the burst and its age alone, so particles stop, run and repeat with the game's frames.
// No Godot in here.
#pragma once

#include <array>
#include <map>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

#include "bursts.hpp"

namespace gba3d {

/// What a particle is drawn as (particles.gdshader's shapes, in order).
enum class ParticleShape : int { Droplet, Puff, Leaf, Bubble, Star };
constexpr auto names(emerald::Tag<ParticleShape>) { return std::array{"droplet", "puff", "leaf", "bubble", "star"}; }

/// Particles that fly out together, in tiles and seconds.
struct Spray {
    ParticleShape shape = ParticleShape::Droplet;
    int count = 8;
    int step = 0;             // the step of the game's animation they fly at
    int every = 0;            // and again every so many steps after it (0: once)
    float radius = 0;         // how far from the middle they start
    float height = 0;         // and how far above the ground
    float out = 0, up = 0;    // how fast they fly
    float fall = 0;           // what pulls them down, a second each second
    float drag = 0;           // how soon the air stops them (0: never)
    float to_sides = 0;       // 0: all round; 1: only east and west
    float sway = 0;           // how far they swing as they go
    float spin = 0;           // radians a second
    float size = 0.1f, grow = 1;   // at the start, and how many times that at the end
    float life = 0.5f;
    float opacity = 1;
    std::array<float, 3> colour{1, 1, 1};
    std::optional<std::array<float, 3>> other_colour;   // a third have it
};

struct Particle {
    ParticleShape shape = ParticleShape::Droplet;
    float x = 0, y = 0, z = 0;   // from the burst's place on the ground: east, up, south
    float size = 0;
    float turn = 0;              // radians
    float opacity = 0;
    std::array<float, 3> colour{1, 1, 1};
};

struct ParticleLooks {
    std::map<emerald::EffectKind, std::vector<Spray>> effects;

    /// Parse looks.json's text; nothing, and `error` says why, if it isn't right.
    static std::optional<ParticleLooks> parse(std::string_view json, std::string& error);

    /// Adds the particles of a burst `seconds` after it began.
    void add(const Burst& burst, float seconds, std::vector<Particle>& to) const;
};

}  // namespace gba3d
