// Which 3D character stands in for which GBA sprite. Keys are object graphics names from
// the decomp (OBJ_EVENT_GFX_*, without the prefix; see bpee.json "object_gfx"), so the
// same look appears wherever the game uses that sprite. Sprites without a look (Pokémon,
// item balls, dolls, the moving truck, people from later towns) stay capsules.
//
// Models are from Quaternius's Ultimate Animated Character Pack (CC0). Colours are set per
// material in the spirit of the GBA sprites; the pack's own "Skin" is near-black in these
// exports, so every look sets it. Heights are in tiles: the player is 1.5 (the sprite is
// two tiles tall), adults a little taller, children shorter.
#pragma once

#include <map>
#include <string>

#include <godot_cpp/variant/color.hpp>

namespace gba3d {

/// A model file in assets/quaternius_characters, its colours by material name, its height
/// in tiles, and a sideways stretch for heavier builds.
struct CharacterLook {
    std::string model;
    std::map<std::string, godot::Color> colours;
    float height = 1.5f, width = 1.f;
    bool operator==(const CharacterLook&) const = default;
};

namespace characters {

/// The look for an object graphics name, or null to draw a capsule.
const CharacterLook* for_gfx(const std::string& gfx);
/// The player's look by gPlayerAvatar.gender (0 = Brendan, 1 = May).
const CharacterLook& for_player(int gender);

}  // namespace characters

}  // namespace gba3d
