// The doors of the models placed in the 3D view, opened and closed as the game does its own.
#pragma once

#include <vector>

#include <godot_cpp/classes/node3d.hpp>

#include "presentation.hpp"

namespace gba3d {

class WorldDoors {
public:
    void clear() { leaves_.clear(); }
    /// Finds the doors under a placed model's node; `xf` is the node's place in the world. A door
    /// is a mesh named door_swing_<side> (hinged on that side as seen
    /// from the front, at its origin, and opening inwards) or door_slide_<side> (sliding its
    /// own width that way, into the wall; door_slide_up its own height) or door_narrow_<side>
    /// (narrowing towards its origin on that side, for a plain pane whose wall is too short to
    /// slide into).
    /// See tools/blender/overworld/README.md, Doors.
    void find(godot::Node* node, const godot::Transform3D& xf);
    /// Moves them to where they are at `frame` (Presentation::door_open).
    void update(const Presentation& presentation, double frame);

private:
    struct Leaf {
        godot::Node3D* node = nullptr;
        godot::Transform3D closed;
        int x = 0, y = 0;      // the map tile it stands on
        float turn = 0;        // how far it swings, in radians
        godot::Vector3 slide;  // or slides, along its own axes
        bool narrow = false;   // or narrows to nothing, about its origin
        float open = 0;        // as drawn now
    };
    std::vector<Leaf> leaves_;
};

}  // namespace gba3d
