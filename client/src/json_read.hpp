// Reading the client's JSON asset files without exceptions, which the web build can't catch
// (docs/web.md): parse() gives a null document for bad JSON, and value() the default for a
// key that is missing or of another type, where nlohmann's own would throw.
#pragma once

#include <string>
#include <string_view>
#include <vector>

#include "nlohmann/json.hpp"

namespace gba3d::json_read {

using Json = nlohmann::json;

/// The document, or null (not an object) if the text isn't JSON.
inline Json parse(std::string_view text) {
    Json j = Json::parse(text.begin(), text.end(), nullptr, false);
    return j.is_discarded() ? Json() : j;
}

/// j[key] if j is an object holding it, or null.
inline const Json& field(const Json& j, const char* key) {
    static const Json none;
    if (!j.is_object()) return none;
    auto it = j.find(key);
    return it == j.end() ? none : *it;
}

inline float number(const Json& v, float def) { return v.is_number() ? v.get<float>() : def; }
inline int integer(const Json& v, int def) { return v.is_number_integer() ? v.get<int>() : def; }
inline std::string string(const Json& v, const std::string& def) { return v.is_string() ? v.get<std::string>() : def; }

inline float number(const Json& j, const char* key, float def) { return number(field(j, key), def); }
inline int integer(const Json& j, const char* key, int def) { return integer(field(j, key), def); }
inline std::string string(const Json& j, const char* key, const std::string& def) { return string(field(j, key), def); }

/// The numbers in j[key], or none if it isn't an array of numbers.
inline std::vector<float> numbers(const Json& j, const char* key) {
    std::vector<float> out;
    const Json& a = field(j, key);
    if (!a.is_array()) return out;
    for (const auto& v : a) {
        if (!v.is_number()) return {};
        out.push_back(v.get<float>());
    }
    return out;
}

/// j[key] if it is an array (or an object, to walk its items), else an empty one.
inline const Json& array(const Json& j, const char* key) {
    static const Json empty = Json::array();
    const Json& a = field(j, key);
    return a.is_array() ? a : empty;
}
inline const Json& object(const Json& j, const char* key) {
    static const Json empty = Json::object();
    const Json& o = field(j, key);
    return o.is_object() ? o : empty;
}

}  // namespace gba3d::json_read
