#include "dialogue_box.hpp"

#include <algorithm>
#include <cmath>

#include <godot_cpp/classes/camera3d.hpp>
#include <godot_cpp/classes/directional_light3d.hpp>
#include <godot_cpp/classes/environment.hpp>
#include <godot_cpp/classes/packed_scene.hpp>
#include <godot_cpp/classes/resource_loader.hpp>
#include <godot_cpp/classes/time.hpp>
#include <godot_cpp/classes/viewport_texture.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

#include "game_session.hpp"
#include "intents.hpp"
#include "window_layout.hpp"

using namespace godot;
using namespace emerald;

namespace gba3d {

namespace {

constexpr int IconPixels = 192;      // the phone's picture, sharp on a 3x screen
constexpr float IconLines = 1.9f;   // its height on the window, in lines of text
constexpr float IconTurnFrames = 72; // a full turn: 8 pictures of 9 frames each (Task_SpinPokenavIcon)

std::vector<std::string> lines_of(const std::string& s) {
    std::vector<std::string> out;
    size_t start = 0;
    for (size_t i; (i = s.find('\n', start)) != std::string::npos; start = i + 1)
        out.push_back(s.substr(start, i - start));
    out.push_back(s.substr(start));
    return out;
}
}  // namespace

void DialogueBox::_process(double delta) {
    const Snapshot& s = session->snapshot();
    const TextInfo* text = s.mode != Mode::Screen && s.text ? &*s.text : nullptr;
    set_visible(text != nullptr);
    if (icon_view_) {
        // it turns only while there is a call to see it in
        bool calling = text && text->kind == TextKind::Call;
        icon_view_->set_update_mode(calling ? SubViewport::UPDATE_ALWAYS : SubViewport::UPDATE_DISABLED);
    }
    if (!text) return;
    page_ = text->box();
    call_ = text->kind == TextKind::Call;
    menu_.reset();
    if (s.menu && s.menu->kind == MenuKind::YesNo && !s.menu->items.empty()) menu_ = s.menu;
    update_style();
    if (call_) load_icon(style_->icon);
    if (icon_) {
        icon_turn_ = std::fmod(icon_turn_ + static_cast<float>(delta) * 60.f / IconTurnFrames, 1.f);
        icon_->set_rotation(Vector3(0, icon_turn_ * 6.2831853f, 0));
    }
    // the game's down arrow, only at a page prompt (there's more text); the last page waits
    // for A without one, as on the GBA
    arrow_ = text->waiting;
    queue_redraw();
}

void DialogueBox::layout() {
    measure();
    Vector2 size = get_size();
    float max_w = size.x - 2 * margin();
    float w = std::min(max_w, font_size_ * 26.f);
    float h = 2 * pad().y + 2 * line_height_;
    box_ = Rect2((size.x - w) / 2, size.y - h - margin() * window_layout::EdgeMargin, w, h);
    text_at_ = box_.position + Vector2(text_left(), pad().y);
    if (menu_) {
        Vector2 ms;
        in_style(*menu_style_, [&] { ms = choice_box_size(menu_->items); });
        menu_box_ = Rect2(box_.get_end().x - ms.x, box_.position.y - ms.y - px_ * 4, ms.x, ms.y);
    }
}

float DialogueBox::fitted_font_size(const std::vector<std::string>& lines) const {
    // the game wraps its lines for its own 6-pixel font, so a rare one is too wide in this one:
    // its page's text is drawn smaller, in a box that stays as it is
    float widest = 0;
    for (const auto& line : lines) widest = std::max(widest, text_width(line));
    float room = box_.get_end().x - pad().x - text_at_.x;
    return widest > room ? font_size_ * room / widest : font_size_;
}

void DialogueBox::draw_more_arrow(Vector2 c, float w) {
    auto shape = [&](float inset) {
        // the point's edges run at 45°, so the inner shape's shoulder rises to keep the outline even
        float h = w / 2 - inset, top = -w / 2 + inset, shoulder = -inset * 0.414f, tip = w / 2 - inset * 1.414f;
        PackedVector2Array pts;
        pts.push_back(c + Vector2(-h, top));
        pts.push_back(c + Vector2(h, top));
        pts.push_back(c + Vector2(h, shoulder));
        pts.push_back(c + Vector2(0, tip));
        pts.push_back(c + Vector2(-h, shoulder));
        return pts;
    };
    draw_colored_polygon(shape(0), style_->arrow_outline);
    draw_colored_polygon(shape(w * 0.14f), style_->arrow);
}

float DialogueBox::text_left() const {
    // the GBA prints a call's text 32 pixels in, past the icon (InitMatchCallTextPrinter)
    return pad().x + (style_->icon.empty() ? 0.f : line_height_ * 1.9f);
}

void DialogueBox::load_icon(const std::string& name) {
    if (icon_name_ == name) return;
    icon_name_ = name;
    if (icon_view_) icon_view_->queue_free();
    icon_view_ = nullptr;
    icon_ = nullptr;
    if (name.empty()) return;
    String path = String("res://assets/") + name.c_str() + ".glb";
    Ref<PackedScene> scene;
    if (ResourceLoader::get_singleton()->exists(path)) scene = ResourceLoader::get_singleton()->load(path);
    if (scene.is_null()) {
        UtilityFunctions::push_warning("phone icon ", path, " not found");
        return;
    }
    // a world of its own with just the phone, its light and a camera, seen through a texture
    icon_view_ = memnew(SubViewport);
    icon_view_->set_name("CallIcon");
    icon_view_->set_size(Vector2i(IconPixels, IconPixels));
    icon_view_->set_use_own_world_3d(true);
    icon_view_->set_transparent_background(true);
    icon_view_->set_msaa_3d(Viewport::MSAA_4X);
    icon_view_->set_update_mode(SubViewport::UPDATE_DISABLED);
    add_child(icon_view_);
    auto* camera = memnew(Camera3D);
    camera->set_projection(Camera3D::PROJECTION_ORTHOGONAL);
    camera->set_size(1.04f);   // the model is one tall
    camera->set_position(Vector3(0, 0, 3));
    Ref<Environment> env;
    env.instantiate();
    env->set_background(Environment::BG_CLEAR_COLOR);
    env->set_ambient_source(Environment::AMBIENT_SOURCE_COLOR);
    env->set_ambient_light_color(Color(1, 1, 1));
    env->set_ambient_light_energy(1.1f);
    camera->set_environment(env);
    icon_view_->add_child(camera);
    auto* light = memnew(DirectionalLight3D);
    light->set_rotation(Vector3(-0.8f, -0.6f, 0));
    light->set_param(Light3D::PARAM_ENERGY, 1.5f);
    icon_view_->add_child(light);
    icon_ = Object::cast_to<Node3D>(scene->instantiate());
    icon_view_->add_child(icon_);
}

void DialogueBox::draw_call_icon(Vector2 c, float h) {
    if (icon_view_) draw_texture_rect(icon_view_->get_texture(), Rect2(c - Vector2(h, h) / 2, Vector2(h, h)), false);
}

void DialogueBox::_draw() {
    layout();
    style_->draw(this, box_, px_);
    auto lines = lines_of(page_);
    if (!style_->icon.empty())
        draw_call_icon(box_.position + Vector2(pad().x + line_height_ * 0.8f, box_.size.y / 2),
                       line_height_ * IconLines);
    font_size_ = fitted_font_size(lines);
    for (size_t i = 0; i < lines.size(); i++) draw_text(lines[i], text_at_ + Vector2(0, i * line_height_));
    if (arrow_) {
        float t = Time::get_singleton()->get_ticks_msec() / 1000.f;
        float bob = (std::abs(std::sin(t * 4.5f)) - 0.5f) * px_ * 2.f;
        // where the game draws it: at its text printer's position, just after the last
        // character printed on the page
        float w = font_size_ * 0.8f;
        size_t last = lines.size() - 1;
        Vector2 c =
            text_at_ + Vector2(text_width(lines[last]) + font_size_ * 0.2f + w / 2, (last + 0.5f) * line_height_ + bob);
        draw_more_arrow(c, w);
    }
    measure();   // the page's text may have been smaller
    if (menu_) in_style(*menu_style_, [&] { draw_choices(menu_box_, menu_->items, menu_->cursor); });
}

}  // namespace gba3d
