// The banner a field move (Fly, Surf, Cut...) shows its Pokémon in (Snapshot::field_move_banner):
// drawn with the GBA's own pixels, the band of the GBA screen it covers, the streaks and the
// Pokémon's own sprite, laid over the stage at the GBA screen's height and widened to the stage
// by stretching its edge columns (the streaks are horizontal). It's only shown, never clicked.
#pragma once

#include <optional>

#include <godot_cpp/classes/control.hpp>

#include "snapshot.hpp"

namespace gba3d {

class GameSession;

class FieldMoveBanner : public godot::Control {
    GDCLASS(FieldMoveBanner, godot::Control)

public:
    GameSession* session = nullptr;

    void _ready() override;
    void _process(double delta) override;
    bool _has_point(const godot::Vector2&) const override { return false; }
    void _draw() override;

protected:
    static void _bind_methods() {}

private:
    std::optional<emerald::FieldMoveBanner> banner_;
};

}  // namespace gba3d
