// What the game's screen does to the field while it reworks it (a battle transition's main
// effect), redone over the stage (Snapshot::field_composite): a shader that takes, for each game
// pixel, where its field picture comes from on the stage (moved, in mosaic blocks), how bright
// it is and how faded, and what covers it (the game's own pixel, or a colour blended over it).
// So any transition the game plays shows over the 2D or 3D view until the screen goes dark.
#pragma once

#include <memory>

#include <godot_cpp/classes/color_rect.hpp>
#include <godot_cpp/classes/image_texture.hpp>
#include <godot_cpp/classes/shader_material.hpp>

#include "gba_video.hpp"

namespace gba3d {

class GameSession;

class BattleTransitionOverlay : public godot::ColorRect {
    GDCLASS(BattleTransitionOverlay, godot::ColorRect)

public:
    GameSession* session = nullptr;

    void _ready() override;
    void _process(double delta) override;

protected:
    static void _bind_methods() {}

private:
    godot::Ref<godot::ShaderMaterial> mat_;
    godot::Ref<godot::ImageTexture> field_, overlay_;
    const emerald::FieldComposite* shown_ = nullptr;
    std::shared_ptr<const emerald::FieldComposite> held_;
};

}  // namespace gba3d
