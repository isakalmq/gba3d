// Which 3D character stands in for which GBA sprite, from the game's data
// (assets/characters/looks_<game code>.json, by hand; docs/game-data.md). Keys are object
// graphics names (bpee.json "object_gfx"), so the same look appears wherever the game uses
// that sprite. Sprites without a look stay capsules.
//
// Models are from Quaternius's Ultimate Animated Character Pack (CC0). Heights are in tiles.
#pragma once

#include <map>
#include <optional>
#include <string>
#include <vector>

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

class CharacterLooks {
public:
    /// The looks of the game with this code (BPEE), or none (with a warning) if it has no file
    /// or the file doesn't parse.
    static CharacterLooks load(const std::string& game_code);
    /// Parses a looks file's text; nothing if it isn't valid (`error` says why).
    static std::optional<CharacterLooks> parse(const std::string& json, std::string& error);

    /// The look for an object graphics name, or null to draw a capsule.
    const CharacterLook* for_gfx(const std::string& gfx) const;
    /// The player's look by gPlayerAvatar.gender, or null (a capsule).
    const CharacterLook* for_player(int gender) const;

private:
    std::map<std::string, CharacterLook> by_gfx_;
    std::vector<std::string> player_;   // a look's name by gender
};

}  // namespace gba3d
