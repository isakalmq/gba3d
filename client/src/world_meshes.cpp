#include "world_meshes.hpp"

#include <algorithm>
#include <cmath>

#include <godot_cpp/classes/image_texture.hpp>

using namespace godot;
using namespace emerald;

namespace gba3d {

Ref<StandardMaterial3D> plain_material(Color c) {
    Ref<StandardMaterial3D> m;
    m.instantiate();
    m->set_albedo(c);
    m->set_roughness(0.9f);
    return m;
}

Ref<ArrayMesh> terrain_mesh(const TerrainMesh& t) {
    size_t n = t.vertex_count();
    PackedVector3Array pos, nrm;
    PackedColorArray col;
    PackedVector2Array uv, uv2;
    PackedInt32Array idx;
    pos.resize(static_cast<int64_t>(n));
    nrm.resize(static_cast<int64_t>(n));
    col.resize(static_cast<int64_t>(n));
    uv.resize(static_cast<int64_t>(n));
    uv2.resize(static_cast<int64_t>(n));
    for (size_t i = 0; i < n; i++) {
        auto k = static_cast<int64_t>(i);
        pos.set(k, Vector3(t.positions[i * 3], t.positions[i * 3 + 1], t.positions[i * 3 + 2]));
        nrm.set(k, Vector3(t.normals[i * 3], t.normals[i * 3 + 1], t.normals[i * 3 + 2]));
        col.set(k, Color(t.colours[i * 3], t.colours[i * 3 + 1], t.colours[i * 3 + 2]));
        uv.set(k, Vector2(t.attributes[i * 4], t.attributes[i * 4 + 1]));
        uv2.set(k, Vector2(t.attributes[i * 4 + 2], t.attributes[i * 4 + 3]));
    }
    for (auto [i, depth] : t.shadows) {
        Color c = col[i];
        c.a = 1.f - depth;
        col.set(i, c);
    }
    PackedFloat32Array crisp;
    if (!t.crisp.empty()) {
        crisp.resize(static_cast<int64_t>(4 * n));
        crisp.fill(0);
        float* out = crisp.ptrw();
        for (const auto& f : t.crisp) {
            const float v[] = {f.colour.r, f.colour.g, f.colour.b, f.share};
            for (int k = 0; k < 4; k++) out[4 * f.vertex + k] = v[k];
        }
    }
    idx.resize(static_cast<int64_t>(t.indices.size()));
    for (size_t i = 0; i < t.indices.size(); i++) idx.set(static_cast<int64_t>(i), static_cast<int32_t>(t.indices[i]));
    Array arrays;
    arrays.resize(Mesh::ARRAY_MAX);
    arrays[Mesh::ARRAY_VERTEX] = pos;
    arrays[Mesh::ARRAY_NORMAL] = nrm;
    arrays[Mesh::ARRAY_COLOR] = col;
    arrays[Mesh::ARRAY_TEX_UV] = uv;
    arrays[Mesh::ARRAY_TEX_UV2] = uv2;
    if (!crisp.is_empty()) arrays[Mesh::ARRAY_CUSTOM0] = crisp;
    arrays[Mesh::ARRAY_INDEX] = idx;
    Ref<ArrayMesh> mesh;
    mesh.instantiate();
    const auto floats = static_cast<int64_t>(Mesh::ARRAY_CUSTOM_RGBA_FLOAT) << Mesh::ARRAY_FORMAT_CUSTOM0_SHIFT;
    if (n) mesh->add_surface_from_arrays(Mesh::PRIMITIVE_TRIANGLES, arrays, {}, {}, crisp.is_empty() ? 0 : floats);
    return mesh;
}

Ref<ArrayMesh> marker_box(float size) {
    PackedVector3Array pos, nrm;
    PackedVector2Array uv;
    PackedInt32Array idx;
    const Vector3 axes[3] = {Vector3(1, 0, 0), Vector3(0, 1, 0), Vector3(0, 0, 1)};
    for (int a = 0; a < 3; a++)
        for (float sign : {1.f, -1.f}) {
            Vector3 n = axes[a] * sign, u = axes[(a + 1) % 3], v = axes[(a + 2) % 3];
            if (sign < 0) std::swap(u, v);   // keep each face's winding outward
            auto base = static_cast<int32_t>(pos.size());
            const float corners[4][2] = {{-1, -1}, {1, -1}, {1, 1}, {-1, 1}};
            for (const auto& c : corners) {
                Vector3 p = (n + u * c[0] + v * c[1]) * (size / 2) + Vector3(0, size / 2, 0);
                pos.push_back(p);
                nrm.push_back(n);
                uv.push_back(Vector2((c[0] + 1) / 2, (c[1] + 1) / 2));
            }
            for (int k : {0, 2, 1, 0, 3, 2}) idx.push_back(base + k);   // clockwise from outside
        }
    Array arrays;
    arrays.resize(Mesh::ARRAY_MAX);
    arrays[Mesh::ARRAY_VERTEX] = pos;
    arrays[Mesh::ARRAY_NORMAL] = nrm;
    arrays[Mesh::ARRAY_TEX_UV] = uv;
    arrays[Mesh::ARRAY_INDEX] = idx;
    Ref<ArrayMesh> mesh;
    mesh.instantiate();
    mesh->add_surface_from_arrays(Mesh::PRIMITIVE_TRIANGLES, arrays);
    return mesh;
}

Ref<StandardMaterial3D> marker_material(Color fill, Color frame) {
    constexpr int N = 64;
    Ref<Image> img = Image::create_empty(N, N, true, Image::FORMAT_RGB8);
    for (int y = 0; y < N; y++)
        for (int x = 0; x < N; x++) {
            bool line =
                std::abs(x - y) <= 2 || std::abs(x + y - (N - 1)) <= 2 || x < 3 || y < 3 || x >= N - 3 || y >= N - 3;
            img->set_pixel(x, y, line ? frame : fill);
        }
    img->generate_mipmaps();
    Ref<StandardMaterial3D> m = plain_material(Color(1, 1, 1));
    m->set_texture(BaseMaterial3D::TEXTURE_ALBEDO, ImageTexture::create_from_image(img));
    return m;
}

Ref<BoxMesh> box(Vector3 size) {
    Ref<BoxMesh> b;
    b.instantiate();
    b->set_size(size);
    return b;
}

Transform3D xform(const Xform& t) {
    const auto& b = t.basis;
    return Transform3D(Basis(b[0][0], b[0][1], b[0][2], b[1][0], b[1][1], b[1][2], b[2][0], b[2][1], b[2][2]),
                       Vector3(t.origin[0], t.origin[1], t.origin[2]));
}

Ref<Image> image(const std::vector<uint8_t>& bytes, int width, int height, Image::Format format) {
    PackedByteArray data;
    data.resize(static_cast<int64_t>(bytes.size()));
    std::copy(bytes.begin(), bytes.end(), data.ptrw());
    return Image::create_from_data(width, height, false, format, data);
}

}  // namespace gba3d
