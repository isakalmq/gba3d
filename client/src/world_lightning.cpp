#include "world_lightning.hpp"

#include <algorithm>

#include <godot_cpp/classes/resource_loader.hpp>
#include <godot_cpp/classes/shader.hpp>
#include <godot_cpp/core/math.hpp>

using namespace godot;

namespace gba3d {

namespace {

/// How long a stroke is seen, in seconds. It fades once: a stroke that flickers is hard on the eyes.
constexpr float Life = 0.5f;
/// Half the width of the stroke with its glow, and of the glow where it hits, in tiles.
constexpr float HalfWidth = 0.42f, GlowSize = 2.6f;

}  // namespace

/// The mesh being made: strips that face the eye. UV.x goes across, COLOR.r is how strong it is
/// there and COLOR.g is 1 for the round glow.
struct WorldLightning::Ribbons {
    Vector3 eye;
    PackedVector3Array vertices;
    PackedVector2Array uvs;
    PackedColorArray colours;
    PackedInt32Array indices;

    void quad() {
        const int n = static_cast<int>(vertices.size());
        for (int i : {0, 1, 2, 2, 1, 3}) indices.push_back(n + i);
    }
    void put(Vector3 at, Vector2 uv, const Color& colour) {
        vertices.push_back(at);
        uvs.push_back(uv);
        colours.push_back(colour);
    }
    void ribbon(const std::vector<Vector3>& line, float from, float to) {
        const size_t last = line.size() - 1;
        for (size_t i = 0; i <= last; i++) {
            const float t = static_cast<float>(i) / static_cast<float>(last), strong = Math::lerp(from, to, t);
            const Vector3 along = line[std::min(i + 1, last)] - line[i > 0 ? i - 1 : 0];
            const Vector3 across = along.cross(line[i] - eye).normalized() * HalfWidth * (0.4f + 0.6f * strong);
            if (i < last) quad();
            put(line[i] - across, Vector2(0, t), Color(strong, 0, 0));
            put(line[i] + across, Vector2(1, t), Color(strong, 0, 0));
        }
    }
    void glow(Vector3 at) {
        const Vector3 toward = (eye - at).normalized();
        const Vector3 right = Vector3(0, 1, 0).cross(toward).normalized() * GlowSize;
        const Vector3 up = toward.cross(right);
        at += toward * GlowSize;   // before the ground it lights
        quad();
        put(at - right - up, Vector2(0, 0), Color(1, 1, 0));
        put(at + right - up, Vector2(1, 0), Color(1, 1, 0));
        put(at - right + up, Vector2(0, 1), Color(1, 1, 0));
        put(at + right + up, Vector2(1, 1), Color(1, 1, 0));
    }
};

void WorldLightning::setup(Node* parent) {
    mesh_.instantiate();
    material_.instantiate();
    material_->set_shader(ResourceLoader::get_singleton()->load("res://assets/weather/lightning.gdshader"));
    node_ = memnew(MeshInstance3D);
    node_->set_name("Lightning");
    node_->set_mesh(mesh_);
    node_->set_material_override(material_);
    node_->set_cast_shadows_setting(GeometryInstance3D::SHADOW_CASTING_SETTING_OFF);
    node_->set_visible(false);
    parent->add_child(node_);
}

std::vector<Vector3> WorldLightning::jagged(Vector3 from, Vector3 to, float swing, int halvings) {
    std::vector<Vector3> line{from, to};
    for (int n = 0; n < halvings; n++, swing *= 0.55f) {
        std::vector<Vector3> finer;
        for (size_t i = 0; i + 1 < line.size(); i++) {
            finer.push_back(line[i]);
            finer.push_back(line[i].lerp(line[i + 1], random(0.4f, 0.6f)) +
                            Vector3(random(-swing, swing), 0, random(-swing, swing) * 0.4f));
        }
        finer.push_back(line.back());
        line = std::move(finer);
    }
    return line;
}

void WorldLightning::strike(Vector3 at, float height, Vector3 eye) {
    Ribbons ribbons{eye, {}, {}, {}, {}};
    const Vector3 top = at + Vector3(random(-0.2f, 0.2f) * height, height, 0);
    const auto stroke = jagged(top, at, height * 0.12f, 5);
    ribbons.ribbon(stroke, 1, 1);
    const int branches = 3 + static_cast<int>(random(0, 2.99f));
    for (int i = 0; i < branches; i++) {
        const auto root = stroke[static_cast<size_t>(random(0.3f, 0.85f) * static_cast<float>(stroke.size()))];
        const float reach = (root.y - at.y) * random(0.35f, 0.6f), side = random(0, 1) < 0.5f ? -1.f : 1.f;
        const Vector3 tip = root + Vector3(side * reach * random(0.6f, 1.1f), -reach, random(-0.2f, 0.2f) * reach);
        ribbons.ribbon(jagged(root, tip, reach * 0.14f, 3), 0.55f, 0);
    }
    ribbons.glow(at);

    Array arrays;
    arrays.resize(Mesh::ARRAY_MAX);
    arrays[Mesh::ARRAY_VERTEX] = ribbons.vertices;
    arrays[Mesh::ARRAY_TEX_UV] = ribbons.uvs;
    arrays[Mesh::ARRAY_COLOR] = ribbons.colours;
    arrays[Mesh::ARRAY_INDEX] = ribbons.indices;
    mesh_->clear_surfaces();
    mesh_->add_surface_from_arrays(Mesh::PRIMITIVE_TRIANGLES, arrays);
    age_ = 0;
    material_->set_shader_parameter("strength", 1.0f);
    node_->set_visible(true);
}

void WorldLightning::update(float delta) {
    if (!node_->is_visible()) return;
    age_ += delta;
    const float left = 1 - age_ / Life;
    if (left <= 0) return clear();
    material_->set_shader_parameter("strength", std::min(1.f, 1.6f * left));
}

void WorldLightning::clear() { node_->set_visible(false); }

}  // namespace gba3d
