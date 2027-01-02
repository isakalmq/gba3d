#include "world_meshes.hpp"
#include "terrain_horizon.hpp"

#include <algorithm>
#include <cmath>
#include <map>
#include <utility>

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

static auto terrain_chunks(const TerrainMesh& t) {
    // the triangles of each chunk, by where their first corner lies
    std::map<std::pair<int, int>, std::vector<size_t>> chunks;
    for (size_t i = 0; i + 2 < t.indices.size(); i += 3) {
        const float* p = &t.positions[size_t{3} * t.indices[i]];
        auto chunk = [&](float at) { return static_cast<int>(std::floor(at / ChunkTiles)); };
        chunks[{chunk(p[0]), chunk(p[2])}].push_back(i);
    }
    return chunks;
}

static auto cave_daylight(const TerrainMesh& t) {
    std::vector<float> daylight(t.shadows.empty() ? 0 : t.vertex_count(), 1.f);
    for (auto [i, depth] : t.shadows) daylight[i] = 1.f - depth;
    return daylight;
}

std::vector<Ref<ArrayMesh>> terrain_meshes(const TerrainMesh& t) {
    const TerrainHorizon horizon(t);
    constexpr uint32_t None = UINT32_MAX;
    // what only some vertices have, by vertex
    std::vector<uint32_t> crisp_of(t.crisp.empty() ? 0 : t.vertex_count(), None);
    for (size_t i = 0; i < t.crisp.size(); i++) crisp_of[t.crisp[i].vertex] = static_cast<uint32_t>(i);
    const auto daylight = cave_daylight(t);

    std::vector<Ref<ArrayMesh>> meshes;
    std::vector<uint32_t> in_chunk(t.vertex_count(), None);   // a vertex's number in the chunk being made
    std::vector<uint32_t> vertices;                           // and the chunk's vertices, by that number
    for (const auto& [at, triangles] : terrain_chunks(t)) {
        vertices.clear();
        PackedInt32Array idx;
        idx.resize(static_cast<int64_t>(3 * triangles.size()));
        int32_t* to = idx.ptrw();
        for (size_t first : triangles)
            for (size_t k = first; k < first + 3; k++) {
                uint32_t& number = in_chunk[t.indices[k]];
                if (number == None) {
                    number = static_cast<uint32_t>(vertices.size());
                    vertices.push_back(t.indices[k]);
                }
                *to++ = static_cast<int32_t>(number);
            }
        const auto n = static_cast<int64_t>(vertices.size());
        PackedVector3Array pos, nrm;
        PackedColorArray col;
        PackedVector2Array uv, uv2;
        PackedFloat32Array crisp, occlusion;
        occlusion.resize(n);
        float* shade = occlusion.ptrw();
        pos.resize(n), nrm.resize(n), col.resize(n), uv.resize(n), uv2.resize(n);
        // filled through pointers: each set() of a packed array is a call into Godot
        Vector3 *pos_to = pos.ptrw(), *nrm_to = nrm.ptrw();
        Color* col_to = col.ptrw();
        Vector2 *uv_to = uv.ptrw(), *uv2_to = uv2.ptrw();
        for (size_t i = 0; i < vertices.size(); i++) {
            const size_t v = vertices[i];
            const float *p = &t.positions[3 * v], *m = &t.normals[3 * v], *c = &t.colours[3 * v],
                        *a = &t.attributes[4 * v];
            shade[i] = horizon.obstruction(p, m);
            pos_to[i] = Vector3(p[0], p[1], p[2]);
            nrm_to[i] = Vector3(m[0], m[1], m[2]);
            col_to[i] = Color(c[0], c[1], c[2], daylight.empty() ? 1.f : daylight[v]);
            uv_to[i] = Vector2(a[0], a[1]);
            uv2_to[i] = Vector2(a[2], a[3]);
            in_chunk[v] = None;
            if (crisp_of.empty() || crisp_of[v] == None) continue;
            if (crisp.is_empty()) {
                crisp.resize(4 * n);
                crisp.fill(0);
            }
            const auto& f = t.crisp[crisp_of[v]];
            const float share[] = {f.colour.r, f.colour.g, f.colour.b, f.share};
            std::copy_n(share, 4, crisp.ptrw() + 4 * i);
        }
        Array arrays;
        arrays.resize(Mesh::ARRAY_MAX);
        arrays[Mesh::ARRAY_VERTEX] = pos;
        arrays[Mesh::ARRAY_NORMAL] = nrm;
        arrays[Mesh::ARRAY_COLOR] = col;
        arrays[Mesh::ARRAY_TEX_UV] = uv;
        arrays[Mesh::ARRAY_TEX_UV2] = uv2;
        arrays[Mesh::ARRAY_CUSTOM1] = occlusion;
        const auto scalar = static_cast<int64_t>(Mesh::ARRAY_CUSTOM_R_FLOAT) << Mesh::ARRAY_FORMAT_CUSTOM1_SHIFT;
        if (!crisp.is_empty()) arrays[Mesh::ARRAY_CUSTOM0] = crisp;
        arrays[Mesh::ARRAY_INDEX] = idx;
        const auto floats = static_cast<int64_t>(Mesh::ARRAY_CUSTOM_RGBA_FLOAT) << Mesh::ARRAY_FORMAT_CUSTOM0_SHIFT;
        Ref<ArrayMesh> mesh;
        mesh.instantiate();
        mesh->add_surface_from_arrays(Mesh::PRIMITIVE_TRIANGLES, arrays, {}, {},
                                      scalar | (crisp.is_empty() ? 0 : floats));
        meshes.push_back(mesh);
    }
    return meshes;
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

Ref<Image> image(const std::vector<float>& values, int width, int height) {
    PackedFloat32Array data;
    data.resize(static_cast<int64_t>(values.size()));
    std::copy(values.begin(), values.end(), data.ptrw());
    return Image::create_from_data(width, height, false, Image::FORMAT_RF, data.to_byte_array());
}

}  // namespace gba3d
