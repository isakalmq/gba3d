#include "button_input.hpp"

#include <cctype>
#include <string>

#include <godot_cpp/classes/input.hpp>

#include "controller.hpp"

using namespace godot;
namespace keys = emerald::keys;

namespace gba3d {

namespace {

struct Named {
    const char* name;
    uint32_t bit;
};
const Named Names[] = {
    {"a", keys::A},       {"b", keys::B},         {"l", keys::L},       {"r", keys::R},
    {"start", keys::Start}, {"select", keys::Select}, {"up", keys::Up},   {"down", keys::Down},
    {"left", keys::Left}, {"right", keys::Right},
};

// Keyboard: physical keys, so the layout doesn't move them.
const std::pair<Key, uint32_t> KeyBindings[] = {
    {KEY_UP, keys::Up}, {KEY_DOWN, keys::Down},   {KEY_LEFT, keys::Left},      {KEY_RIGHT, keys::Right},
    {KEY_Z, keys::A},   {KEY_X, keys::B},         {KEY_ENTER, keys::Start},    {KEY_BACKSPACE, keys::Select},
    {KEY_A, keys::L},   {KEY_S, keys::R},
};

// Gamepads, by Godot's SDL names: the bottom face button is A and the right one B (as on an
// Xbox pad's labels), the shoulders and triggers are L and R, Back/Share is Select.
const std::pair<JoyButton, uint32_t> PadBindings[] = {
    {JOY_BUTTON_DPAD_UP, keys::Up},   {JOY_BUTTON_DPAD_DOWN, keys::Down},   {JOY_BUTTON_DPAD_LEFT, keys::Left},
    {JOY_BUTTON_DPAD_RIGHT, keys::Right}, {JOY_BUTTON_A, keys::A},          {JOY_BUTTON_B, keys::B},
    {JOY_BUTTON_LEFT_SHOULDER, keys::L}, {JOY_BUTTON_RIGHT_SHOULDER, keys::R}, {JOY_BUTTON_START, keys::Start},
    {JOY_BUTTON_BACK, keys::Select},
};
constexpr float StickThreshold = 0.5f, TriggerThreshold = 0.5f;

}  // namespace

uint32_t buttons::from_name(std::string_view name) {
    std::string lower(name);
    for (auto& c : lower) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    for (const auto& n : Names)
        if (lower == n.name) return n.bit;
    return 0;
}

uint32_t ButtonInput::keyboard() {
    uint32_t k = 0;
    auto* input = Input::get_singleton();
    for (auto [key, bit] : KeyBindings)
        if (input->is_physical_key_pressed(key)) k |= bit;
    return k;
}

uint32_t ButtonInput::gamepads() {
    uint32_t k = 0;
    auto* input = Input::get_singleton();
    auto pads = input->get_connected_joypads();
    for (int64_t i = 0; i < pads.size(); i++) {
        int pad = pads[i];
        for (auto [button, bit] : PadBindings)
            if (input->is_joy_button_pressed(pad, button)) k |= bit;
        float x = input->get_joy_axis(pad, JOY_AXIS_LEFT_X), y = input->get_joy_axis(pad, JOY_AXIS_LEFT_Y);
        if (x < -StickThreshold) k |= keys::Left;
        if (x > StickThreshold) k |= keys::Right;
        if (y < -StickThreshold) k |= keys::Up;
        if (y > StickThreshold) k |= keys::Down;
        if (input->get_joy_axis(pad, JOY_AXIS_TRIGGER_LEFT) > TriggerThreshold) k |= keys::L;
        if (input->get_joy_axis(pad, JOY_AXIS_TRIGGER_RIGHT) > TriggerThreshold) k |= keys::R;
    }
    return k;
}

uint32_t ButtonInput::held(bool with_keyboard) const {
    return (with_keyboard ? keyboard() : 0) | gamepads() | touch | script;
}

}  // namespace gba3d
