#include "map_renderer.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <fstream>
#include <iterator>
#include <sstream>

#include <godot_cpp/classes/camera3d.hpp>
#include <godot_cpp/classes/dir_access.hpp>
#include <godot_cpp/classes/directional_light3d.hpp>
#include <godot_cpp/classes/display_server.hpp>
#include <godot_cpp/classes/engine.hpp>
#include <godot_cpp/classes/environment.hpp>
#include <godot_cpp/classes/file_access.hpp>
#include <godot_cpp/classes/image.hpp>
#include <godot_cpp/classes/os.hpp>
#include <godot_cpp/classes/scene_tree.hpp>
#include <godot_cpp/classes/viewport_texture.hpp>
#include <godot_cpp/core/math.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

#include "game_session.hpp"
#include "persistence.hpp"
#include "world_view_3d.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {

constexpr float DimetricDeg = 30.f;    // 30° down: a level tile is twice as wide as it is tall (2:1)
constexpr float GameScale = 32.f;      // the game view's: 2x the GBA's 16 px a tile
constexpr int MaxPixels = 8192;        // per side; bigger maps are drawn at a smaller scale
constexpr float PropHeight = 3.f;      // room above the highest ground for trees and houses
constexpr int SettleFrames = 0; // frames between framing a view and reading it back, beyond the one that draws it

const std::vector<std::string> ViewNames = {"game", "se", "sw", "ne", "nw"};
const std::map<std::string, float> ViewYaws = {
    {"game", 0.f}, {"se", 45.f}, {"sw", -45.f}, {"ne", 135.f}, {"nw", -135.f}};

std::vector<std::string> split(const std::string& s) {
    std::vector<std::string> out;
    std::stringstream in(s);
    for (std::string part; std::getline(in, part, ',');)
        if (!part.empty()) out.push_back(part);
    return out;
}

std::string vec(Vector3 v) {
    std::ostringstream o;
    o << "[" << v.x << ", " << v.y << ", " << v.z << "]";
    return o.str();
}

void put32(PackedByteArray& out, uint32_t v) {
    for (int shift = 24; shift >= 0; shift -= 8) out.push_back(static_cast<uint8_t>(v >> shift));
}

void put_chunk(PackedByteArray& out, const char* type, const PackedByteArray& data) {
    static const auto table = [] {
        std::array<uint32_t, 256> t{};
        for (uint32_t i = 0; i < 256; i++) {
            t[i] = i;
            for (int k = 0; k < 8; k++) t[i] = t[i] & 1 ? 0xEDB88320u ^ (t[i] >> 1) : t[i] >> 1;
        }
        return t;
    }();
    put32(out, static_cast<uint32_t>(data.size()));
    int64_t start = out.size();
    for (int i = 0; i < 4; i++) out.push_back(static_cast<uint8_t>(type[i]));
    out.append_array(data);
    uint32_t crc = 0xFFFFFFFFu;
    const uint8_t* p = out.ptr();
    for (int64_t i = start; i < out.size(); i++) crc = table[(crc ^ p[i]) & 0xFF] ^ (crc >> 8);
    put32(out, ~crc);
}

/// Writes an RGBA picture as a PNG. Image::save_png took longer than drawing the map: it tries
/// every row filter and compresses hard. Here each row is stored as its difference from the one
/// above, and Godot's deflate runs at the level project.godot sets (the fastest).
bool write_png(const Ref<Image>& img, const std::string& path) {
    if (img->is_empty()) return false;
    img->convert(Image::FORMAT_RGBA8);
    const int64_t w = img->get_width(), h = img->get_height(), row = w * 4;
    const PackedByteArray pixels = img->get_data();
    if (pixels.size() < row * h) return false;
    PackedByteArray rows;
    rows.resize((row + 1) * h);
    const uint8_t* in = pixels.ptr();
    uint8_t* to = rows.ptrw();
    for (int64_t y = 0; y < h; y++, in += row) {
        *to++ = 2; // PNG's "up" filter; above the first row is all zero
        for (int64_t x = 0; x < row; x++) *to++ = static_cast<uint8_t>(in[x] - (y ? in[x - row] : 0));
    }
    PackedByteArray png, header;
    for (uint8_t b : {0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A}) png.push_back(b);
    put32(header, static_cast<uint32_t>(w));
    put32(header, static_cast<uint32_t>(h));
    for (uint8_t b : {8, 6, 0, 0, 0}) header.push_back(b); // 8 bits, RGBA, not interlaced
    put_chunk(png, "IHDR", header);
    auto compressed = rows.compress(FileAccess::COMPRESSION_DEFLATE);
    if (compressed.is_empty()) return false;
    put_chunk(png, "IDAT", compressed);
    put_chunk(png, "IEND", {});
    return replace_file(path, {png.ptr(), static_cast<size_t>(png.size())});
}

} // namespace

bool MapRenderer::configure(const std::map<std::string, std::string>& args) {
    auto arg = [&](const char* k) {
        auto it = args.find(k);
        return it == args.end() ? std::string() : it->second;
    };
    // Godot runs in the project's folder: relative paths are the shell's
    std::string pwd = OS::get_singleton()->get_environment("PWD").utf8().get_data();
    auto path = [&](const char* k) {
        std::string p = arg(k);
        return p.empty() || p[0] == '/' || pwd.empty() ? p : pwd + "/" + p;
    };
    out_ = path("render-maps");
    if (out_.empty() || arg("rom").empty()) {
        UtilityFunctions::printerr("--render-maps OUT needs --rom PATH");
        return false;
    }
    std::ifstream f(path("rom"), std::ios::binary);
    if (!f) {
        UtilityFunctions::printerr(String::utf8(("can't read " + path("rom")).c_str()));
        return false;
    }
    rom_ = std::make_unique<RomImage>(std::vector<uint8_t>(std::istreambuf_iterator<char>(f), {}));
    std::string code = emerald::Game::code_in(*rom_);
    const emerald::Game* game = emerald::Game::find(code);
    if (!game) {
        UtilityFunctions::printerr(String::utf8(GameSession::unsupported_game(code).c_str()));
        return false;
    }
    const Data& d = game->data;
    reader_ = std::make_unique<GridReader>(d);
    if (!arg("scale").empty())
        scale_ = std::max(1.f, static_cast<float>(String::utf8(arg("scale").c_str()).to_float()));
    for (const auto& v : split(arg("views").empty() ? "game,se,sw,ne,nw" : arg("views"))) {
        auto it = ViewYaws.find(v);
        if (it == ViewYaws.end()) {
            UtilityFunctions::printerr(String::utf8(("unknown view " + v + " (game, se, sw, ne, nw)").c_str()));
            return false;
        }
        if (v == "game") views_.push_back({v, it->second, std::nullopt, GameScale});
        else views_.push_back({v, it->second, DimetricDeg, scale_});
    }
    auto wanted = split(arg("maps"));
    explicit_maps_ = !arg("maps").empty();
    if (views_.empty() || (explicit_maps_ && wanted.empty())) {
        UtilityFunctions::printerr("empty view or map selection");
        return false;
    }
    for (const auto& name : wanted) {
        if (std::none_of(d.maps.begin(), d.maps.end(), [&](const auto& entry) { return entry.second == name; })) {
            UtilityFunctions::printerr(String::utf8(("unknown map " + name).c_str()));
            return false;
        }
    }
    for (const auto& [id, name] : d.maps)
        if (wanted.empty() || std::find(wanted.begin(), wanted.end(), name) != wanted.end())
            jobs_.push_back({id.first, id.second, name});
    if (jobs_.empty()) {
        UtilityFunctions::printerr("no such maps");
        return false;
    }
    if (DirAccess::make_dir_recursive_absolute(String::utf8(out_.c_str())) != OK) {
        UtilityFunctions::printerr(String::utf8(("can't create " + out_).c_str()));
        return false;
    }
    return true;
}

void MapRenderer::_ready() {
    DisplayServer::get_singleton()->window_set_vsync_mode(DisplayServer::VSYNC_DISABLED); // don't wait for the screen
    // Shaders' clock stands still, so the water in a picture doesn't depend on how many maps
    // were drawn before it, and the maps can be split over several processes.
    Engine::get_singleton()->set_time_scale(0.0);
    viewport_ = memnew(SubViewport);
    viewport_->set_name("Render");
    viewport_->set_use_own_world_3d(true);
    viewport_->set_transparent_background(true);
    viewport_->set_update_mode(SubViewport::UPDATE_ALWAYS);
    viewport_->set_size(Vector2i(64, 64));
    add_child(viewport_);
    world_ = memnew(WorldView3D);
    world_->set_name("World3D");
    viewport_->add_child(world_); // _ready: its camera, sun and environment
    Camera3D* cam = world_->camera();
    cam->set_projection(Camera3D::PROJECTION_ORTHOGONAL);
    cam->set_far(1000.f);
    world_->environment()->set_background(Environment::BG_CLEAR_COLOR); // with the viewport's transparency: no sky
    DirectionalLight3D* sun = world_->sun();
    sun->set_shadow_mode(DirectionalLight3D::SHADOW_ORTHOGONAL);
    sun->set_param(Light3D::PARAM_SHADOW_MAX_DISTANCE, 600.f);
}

void MapRenderer::_process(double) {
    if (!started_) {
        started_ = true;
        start_map();
        return;
    }
    if (job_ >= jobs_.size()) return;
    if (wait_ > 0) {
        wait_--;
        return;
    }
    if (!save_view()) {
        get_tree()->quit(1);
        return;
    }
    if (++view_ < views_.size()) {
        frame_view();
        return;
    }
    finish_map();
}

void MapRenderer::start_map() {
    while (job_ < jobs_.size()) {
        const Job& j = jobs_[job_];
        std::optional<MapGrid> grid = reader_->load(*rom_, j.group, j.num);
        if (!rom_->error().empty()) {
            UtilityFunctions::printerr(String::utf8((j.name + ": " + rom_->error()).c_str()));
            get_tree()->quit(1);
            return;
        }
        if (grid) {
            world_->show_map(*grid, j.name);
            view_ = 0;
            std::ostringstream o;
            auto [w, h] = grid->map_bounds();
            map_w_ = w, map_h_ = h;
            ground_ = world_->map_ground();
            o << "{\"group\": " << j.group << ", \"num\": " << j.num << ", \"name\": \"" << j.name
              << "\", \"width\": " << w << ", \"height\": " << h << ", \"views\": [";
            sidecar_ = o.str();
            frame_view();
            return;
        }
        if (explicit_maps_) {
            UtilityFunctions::printerr(String::utf8(("could not load " + j.name).c_str()));
            get_tree()->quit(1);
            return;
        }
        UtilityFunctions::print(String::utf8(("skipped " + j.name + ": not in the ROM").c_str()));
        job_++;
    }
    get_tree()->quit(0);
}

void MapRenderer::frame_view() {
    const Job& j = jobs_[job_];
    float w = static_cast<float>(map_w_), h = static_cast<float>(map_h_);
    auto [lo_it, hi_it] = std::minmax_element(ground_.begin(), ground_.end());
    float lo = ground_.empty() ? 0.f : *lo_it, hi = ground_.empty() ? 0.f : *hi_it;
    const View& view = views_[view_];
    const float elevation_deg = view.elevation_deg.value_or(world_->camera_pitch());
    float yaw = Math::deg_to_rad(view.yaw_deg), elev = Math::deg_to_rad(elevation_deg);
    Vector3 back(std::cos(elev) * std::sin(yaw), std::sin(elev), std::cos(elev) * std::cos(yaw));
    Vector3 right = Vector3(0, 1, 0).cross(back).normalized(), up = back.cross(right).normalized();
    // the map's box (a tile of margin round it), projected onto the picture plane
    float umin = 1e9f, umax = -1e9f, vmin = 1e9f, vmax = -1e9f;
    for (float x : {-1.f, w + 1.f})
        for (float z : {-1.f, h + 1.f})
            for (float y : {lo - 1.f, hi + PropHeight}) {
                Vector3 p(x, y, z);
                umin = std::min(umin, p.dot(right)), umax = std::max(umax, p.dot(right));
                vmin = std::min(vmin, p.dot(up)), vmax = std::max(vmax, p.dot(up));
            }
    float width = umax - umin, height = vmax - vmin;
    float scale = std::min({view.scale, MaxPixels / width, MaxPixels / height});
    Vector3 centre = right * ((umin + umax) / 2) + up * ((vmin + vmax) / 2);
    Camera3D* cam = world_->camera();
    cam->set_size(height);
    cam->look_at_from_position(centre + back * 400.f, centre, Vector3(0, 1, 0));
    const Vector2i size(std::max(1, static_cast<int>(std::lround(width * scale))),
                        std::max(1, static_cast<int>(std::lround(height * scale))));
    viewport_->set_size(size);
    // where each image's pixel (0, 0) is, and the picture plane's axes: a world point p is
    // at pixel ((p - origin) . right * scale, (p - origin) . down * scale)
    Vector3 origin = right * umin + up * vmax;
    std::ostringstream o;
    o << (view_ ? ", " : "") << "{\"view\": \"" << view.name << "\", \"yaw\": " << view.yaw_deg
      << ", \"elevation\": " << elevation_deg << ", \"image\": \"" << j.group << "_" << j.num << "_" << view.name
      << ".png\", \"width\": " << size.x << ", \"height\": " << size.y << ", \"scale\": " << scale
      << ", \"origin\": " << vec(origin) << ", \"right\": " << vec(right) << ", \"down\": " << vec(-up) << "}";
    sidecar_ += o.str();
    wait_ = SettleFrames;
}

bool MapRenderer::save_view() {
    const Job& j = jobs_[job_];
    Ref<Image> img = viewport_->get_texture()->get_image();
    std::string path =
        out_ + "/" + std::to_string(j.group) + "_" + std::to_string(j.num) + "_" + views_[view_].name + ".png";
    if (img.is_valid() && write_png(img, path)) return true;
    UtilityFunctions::printerr(String::utf8(("can't write " + path).c_str()));
    return false;
}

void MapRenderer::finish_map() {
    const Job& j = jobs_[job_];
    std::ostringstream ground;
    for (size_t i = 0; i < ground_.size(); i++) ground << (i ? "," : "") << ground_[i];
    auto path = out_ + "/" + std::to_string(j.group) + "_" + std::to_string(j.num) + ".json";
    auto json = sidecar_ + "], \"ground\": [" + ground.str() + "]}\n";
    if (!replace_file(path, {reinterpret_cast<const uint8_t*>(json.data()), json.size()})) {
        UtilityFunctions::printerr(String::utf8(("can't write " + path).c_str()));
        get_tree()->quit(1);
        return;
    }
    UtilityFunctions::print(String::utf8(("rendered " + j.name).c_str()));
    job_++;
    start_map();
}

} // namespace gba3d
