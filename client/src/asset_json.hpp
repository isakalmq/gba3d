// The client's own JSON files under res://assets, read into typed values (decode.hpp).
#pragma once

#include <algorithm>
#include <cctype>
#include <optional>
#include <string>

#include <godot_cpp/classes/file_access.hpp>
#include <godot_cpp/variant/color.hpp>
#include <godot_cpp/variant/utility_functions.hpp>
#include <godot_cpp/variant/vector3.hpp>
#include <godot_cpp/variant/vector4.hpp>

#include "decode.hpp"

namespace godot {

/// "#edba99" or "edba99".
inline bool decode_value(const emerald::decode::Json& j, Color& out) {
    if (!j.is_string()) return false;
    std::string hex = j.get<std::string>();
    if (hex.starts_with('#')) hex.erase(0, 1);
    if (hex.size() != 6 || hex.find_first_not_of("0123456789abcdefABCDEF") != std::string::npos) return false;
    out = Color::html(String(hex.c_str()));
    return true;
}
template <class V>
bool decode_vector(const emerald::decode::Json& j, V& out, size_t size) {
    if (!j.is_array() || j.size() != size || !std::all_of(j.begin(), j.end(), [](auto& v) { return v.is_number(); }))
        return false;
    for (size_t i = 0; i < size; i++) out[static_cast<int>(i)] = j[i].template get<float>();
    return true;
}
inline bool decode_value(const emerald::decode::Json& j, Vector3& out) { return decode_vector(j, out, 3); }
inline bool decode_value(const emerald::decode::Json& j, Vector4& out) { return decode_vector(j, out, 4); }

}  // namespace godot

namespace gba3d {

/// The file as a T; nothing, with an error in the log, if it isn't one.
template <class T>
std::optional<T> load_json(const godot::String& path) {
    std::string error;
    auto out = emerald::decode::parse<T>(godot::FileAccess::get_file_as_string(path).utf8().get_data(), error);
    if (!out) godot::UtilityFunctions::push_error(path, ": ", error.c_str());
    return out;
}

/// The file `<start><game code>.json` as a T; a T of its defaults, with a warning, for a game without one.
template <class T>
T load_game_json(const char* start, std::string game_code, const char* what) {
    for (auto& c : game_code) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    const godot::String path = godot::String(start) + game_code.c_str() + ".json";
    if (godot::FileAccess::file_exists(path)) return load_json<T>(path).value_or(T{});
    godot::UtilityFunctions::push_warning("no ", what, " for ", game_code.c_str(), " (", path, ")");
    return {};
}

}  // namespace gba3d
