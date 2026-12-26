#include "world_doors.hpp"

#include <algorithm>
#include <cmath>

#include <godot_cpp/classes/mesh.hpp>
#include <godot_cpp/classes/mesh_instance3d.hpp>
#include <godot_cpp/core/math.hpp>

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {

constexpr float DoorSwingDeg = 88.f;   // a wide open door stands against the side of its doorway

}  // namespace

void WorldDoors::find(Node* node, const Transform3D& xf) {
    if (auto* mi = Object::cast_to<MeshInstance3D>(node); mi && mi->get_mesh().is_valid()) {
        const String name = mi->get_name();
        const bool swings = name.begins_with("door_swing_"), slides = name.begins_with("door_slide_");
        const bool narrows = name.begins_with("door_narrow_");
        if (swings || slides || narrows) {
            const AABB box = mi->get_mesh()->get_aabb();
            const Vector3 at = xf.xform(box.get_center());
            const float side = name.contains("_right") ? 1.f : -1.f;
            Leaf leaf;
            leaf.node = mi;
            leaf.closed = mi->get_transform();
            leaf.x = static_cast<int>(std::floor(at.x));
            leaf.y = static_cast<int>(std::floor(at.z));
            // hinged on the right, the free edge is to the left and goes back (-z)
            if (swings) leaf.turn = -side * Math::deg_to_rad(DoorSwingDeg);
            else if (slides && name.contains("_up")) leaf.slide.y = box.size.y;
            else if (slides) leaf.slide.x = side * box.size.x;
            else leaf.narrow = true;
            leaves_.push_back(leaf);
        }
    }
    for (int i = 0; i < node->get_child_count(); i++) {
        Node* child = node->get_child(i);
        auto* spatial = Object::cast_to<Node3D>(child);
        find(child, spatial ? xf * spatial->get_transform() : xf);
    }
}

void WorldDoors::update(const Presentation& presentation, double frame) {
    for (auto& leaf : leaves_) {
        float open = presentation.door_open(leaf.x, leaf.y, frame);
        if (open == leaf.open) continue;
        leaf.open = open;
        float eased = open * open * (3 - 2 * open);   // it starts and stops gently
        Transform3D move(Basis(Vector3(0, 1, 0), leaf.turn * eased), leaf.slide * eased);
        // all but nothing: a width of 0 would have no normals to light
        if (leaf.narrow) move.basis = Basis::from_scale(Vector3(std::max(1 - eased, 0.01f), 1, 1));
        leaf.node->set_transform(leaf.closed * move);
    }
}

}  // namespace gba3d
