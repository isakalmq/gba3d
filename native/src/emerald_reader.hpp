// Reads Emerald's state from its memory into a Snapshot, once a frame. The game-specific half
// of the snapshot: which symbols, tasks and callbacks say what is on screen, from the
// pokeemerald decomp. Another game (FireRed, Ruby) brings a reader of its own beside this one;
// the Snapshot it fills is the same.
#pragma once

#include <cstdint>

#include "data.hpp"
#include "memory.hpp"
#include "snapshot.hpp"

namespace emerald {

class Tasks;

class EmeraldReader {
public:
    EmeraldReader(Memory& memory, const Data& data) : mem(memory), d(data) {}

    /// The snapshot of the game now. `prev`, the previous snapshot if the game ran on from it,
    /// is needed for what describes a change (map_shift) and what carries over.
    Snapshot read(uint32_t frame, const Snapshot* prev) const;

private:
    struct Frame;
    struct StartMenu;

    /// Whether the field is on screen: the overworld, or a battle's transition over it.
    void read_field_view(Snapshot& s, Frame& f, const Snapshot* prev) const;
    /// The objects on the map, and the player.
    void read_people(Snapshot& s, const Frame& f) const;
    void read_field_effects(Snapshot& s, const Frame& f) const;   // what the game draws round them
    /// The field's message box, a phone call, the map pop-up, Fly and a field move's banner.
    void read_field_texts(Snapshot& s, const Frame& f, const Snapshot* prev) const;
    /// Yes/no, multichoice and the game's own menus over the field.
    void read_menus(Snapshot& s, const Frame& f) const;
    StartMenu read_start_menu_state(const Frame& f) const;
    void decide_mode(Snapshot& s, const Frame& f, const StartMenu& start) const;

    Memory& mem;
    const Data& d;
};

}  // namespace emerald
