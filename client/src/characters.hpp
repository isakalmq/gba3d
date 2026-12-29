// Which 3D character stands in for which GBA sprite, from the game's data
// (assets/characters/looks_<game code>.json, by hand; docs/game-data.md). Keys are object
// graphics names (bpee.json "object_gfx"), so the same look appears wherever the game uses
// that sprite. Sprites without a look stay capsules. Things the game draws as objects (an item ball,
// a tree to cut) have looks too: `still` ones, which aren't animated.
//
// Models are generated ones (assets/characters/generated, tools/blender/characters) or from
// Quaternius's Ultimate Animated Character Pack (CC0). Heights are in tiles.
#pragma once

#include <map>
#include <optional>
#include <string>
#include <vector>

#include <godot_cpp/variant/color.hpp>

namespace gba3d {

/// A model path relative to assets (bare names use quaternius_characters), material tints
/// (generated models carry their own colours), height in tiles, and a sideways stretch for
/// heavier builds. A `still` look is a thing: a model under assets (or one mesh of it, "file#mesh")
/// drawn at its own size and never animated. It keeps the way it was modelled unless it `turns` to
/// face the way its sprite does (a Pokémon, a boat), and the water mirrors it only when `reflection`
/// says so. `mount` is a model under assets that this person always rides (a cyclist's bike); what
/// the player rides comes from the game.
struct CharacterLook {
    /// What the water's reflection shows of a thing: nothing, the thing like a person's, or a thing
    /// that is seen nowhere else (someone unseen on a bridge, given away by the water below).
    enum class Reflection { None, Too, Only };
    std::string model;
    std::map<std::string, godot::Color> colours;
    float height = 1.5f, width = 1.f;
    bool still = false, turns = false;
    Reflection reflection = Reflection::None;
    std::string mount;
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
    /// The look of a berry tree of this kind at this stage (ObjectInfo::plant), or nothing.
    std::optional<CharacterLook> for_plant(const std::string& kind, const std::string& stage) const;
    /// The object graphics name of the player's look by gender ("" if none).
    std::string player_gfx(int gender) const;

private:
    std::map<std::string, CharacterLook> by_gfx_;
    std::vector<std::string> player_;             // a look's name by gender
    std::map<std::string, std::string> plants_;   // a model by stage, with {kind} for the plant's kind
};

}  // namespace gba3d
