// The bursts of water, dust and leaves (Snapshot::effects) as views draw them: each goes on until its particles
// have come down, which takes longer than the game shows its sprite. Part of the Presentation. No Godot.
#pragma once

#include <cstdint>
#include <map>
#include <vector>

#include "snapshot.hpp"

namespace gba3d {

/// A moment of an effect that particles fly from: its start, and every step of its animation after that.
struct Burst {
    emerald::EffectKind kind = emerald::EffectKind::Ash;
    int step = 0;           // of its animation (FieldEffect::step)
    float x = 0, y = 0;     // where, in tiles, as FieldEffect's
    uint32_t start = 0;     // the frame it came in
    uint32_t seed = 0;      // another for each, so no two look the same
};

class Bursts {
public:
    /// How long one is kept, in frames: nothing that flies from it may last longer.
    static constexpr uint32_t Life = 150;

    /// The effects of this frame.
    void update(const std::vector<emerald::FieldEffect>& effects, uint32_t frame);
    /// The map's coordinates moved (Snapshot::map_shift).
    void shift(const emerald::MapShift& by);
    void clear();
    const std::vector<Burst>& all() const { return bursts_; }   // oldest first

private:
    std::vector<Burst> bursts_;
    std::map<int, emerald::FieldEffect> last_;   // the effects of the last frame, by sprite
    uint32_t count_ = 0;
};

}  // namespace gba3d
