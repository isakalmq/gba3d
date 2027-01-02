// What Emerald draws on the field as sprites of its own, besides its people: the marks they leave,
// the icons over their heads, the clouds mirrored in still water and the Pokémon the player surfs
// on. For EmeraldReader.
// `sb1` is where the save block is (gSaveBlock1Ptr).
#pragma once

#include <cstdint>
#include <optional>
#include <vector>

#include "data.hpp"
#include "memory.hpp"
#include "snapshot.hpp"

namespace emerald {

/// Whether an address is in the work RAM, where the save blocks are once the game has started.
inline bool in_wram(uint32_t a) { return a >= 0x02000000 && a < 0x02040000; }

std::vector<GroundMark> read_marks(Memory& mem, const Data& d, uint32_t sb1);
std::vector<FieldEffect> read_effects(Memory& mem, const Data& d, uint32_t sb1);
CloudReflections read_clouds(Memory& mem, const Data& d, uint32_t sb1);
Weather read_weather(Memory& mem, const Data& d);
/// `player_way`: the way the player last moved, which it faces.
std::optional<SurfMount> read_surf_mount(Memory& mem, const Data& d, uint32_t sb1, Dir player_way);

/// Sets every object's emote: the icon the game shows over their head.
void read_emotes(Memory& mem, const Data& d, std::vector<ObjectInfo>& objects);

}  // namespace emerald
