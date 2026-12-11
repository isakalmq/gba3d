#include "battle_transition_overlay.hpp"

#include <cstring>

#include <godot_cpp/classes/image.hpp>
#include <godot_cpp/classes/shader.hpp>

#include "game_session.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {
const char* Code = R"(
shader_type canvas_item;
uniform sampler2D stage_tex : hint_screen_texture, filter_linear;
uniform sampler2D field_map : filter_nearest;    // x, y (game px), brightness, weight
uniform sampler2D overlay_map : filter_nearest;  // rgb, weight (1 = the game's own pixel)
uniform sampler2D game_tex : filter_nearest;
uniform vec4 field_fade = vec4(0.0);             // rgb, amount
uniform vec2 rect_px = vec2(1.0);
const vec2 GAME = vec2(240.0, 160.0);

void fragment() {
    vec2 g = UV * GAME;
    ivec2 p = clamp(ivec2(floor(g)), ivec2(0), ivec2(239, 159));
    vec4 f = texelFetch(field_map, p, 0);
    vec4 o = texelFetch(overlay_map, p, 0);
    vec3 c = vec3(0.0);
    if (f.w != 0.0) {
        // the field picture from where the game takes it: keep this pixel's place within its
        // game pixel, except in a mosaic block (negative weight), which is flat
        vec2 src = f.w < 0.0 ? f.xy : f.xy + fract(g);
        vec2 uv = SCREEN_UV + (src - g) / GAME * rect_px * SCREEN_PIXEL_SIZE;
        vec3 fc = texture(stage_tex, uv).rgb;
        fc = mix(fc, field_fade.rgb, field_fade.a);
        fc = f.z >= 0.0 ? mix(fc, vec3(1.0), f.z) : mix(fc, vec3(0.0), -f.z);
        c += fc * abs(f.w);
    }
    if (o.a > 0.999) c = texelFetch(game_tex, p, 0).rgb;
    else c += o.rgb * o.a * (255.0 / 254.0);
    COLOR = vec4(min(c, vec3(1.0)), 1.0);
})";

template <class T>
PackedByteArray bytes_of(const std::vector<T>& v) {
    PackedByteArray b;
    b.resize(static_cast<int64_t>(v.size() * sizeof(T)));
    std::memcpy(b.ptrw(), v.data(), v.size() * sizeof(T));
    return b;
}
}  // namespace

void BattleTransitionOverlay::_ready() {
    set_anchors_preset(PRESET_FULL_RECT);
    set_mouse_filter(MOUSE_FILTER_IGNORE);
    set_visible(false);
    Ref<Shader> shader;
    shader.instantiate();
    shader->set_code(Code);
    mat_.instantiate();
    mat_->set_shader(shader);
    set_material(mat_);
}

void BattleTransitionOverlay::_process(double) {
    const Snapshot& s = session->snapshot();
    const FieldComposite* c = s.mode != Mode::Screen ? s.field_composite.get() : nullptr;
    set_visible(c != nullptr);
    if (!c || c == shown_) return;
    shown_ = c;
    // the snapshot holding it may go, and a new composite could reuse the address: keep this
    // one alive as long as it's the one shown
    held_ = s.field_composite;
    auto field_img = Image::create_from_data(c->width, c->height, false, Image::FORMAT_RGBAF, bytes_of(c->field));
    auto overlay_img = Image::create_from_data(c->width, c->height, false, Image::FORMAT_RGBA8, bytes_of(c->overlay));
    if (field_.is_null()) {
        field_ = ImageTexture::create_from_image(field_img);
        overlay_ = ImageTexture::create_from_image(overlay_img);
    } else {
        field_->update(field_img);
        overlay_->update(overlay_img);
    }
    const auto& fade = c->field_fade;
    mat_->set_shader_parameter("field_map", field_);
    mat_->set_shader_parameter("overlay_map", overlay_);
    mat_->set_shader_parameter("game_tex", session->screen());
    mat_->set_shader_parameter("field_fade", Color(fade.r / 255.f, fade.g / 255.f, fade.b / 255.f, fade.amount));
    mat_->set_shader_parameter("rect_px", get_size());
}

}  // namespace gba3d
