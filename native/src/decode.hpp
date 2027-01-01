// Reads a JSON file into typed values. A type says once what its JSON looks like, next to its
// definition, and everything else follows from its members' types:
//
//   struct Sway { int frames; std::vector<Step> steps; };
//   constexpr auto fields(Tag<Sway>) { return std::tuple{required("frames", &Sway::frames), ...}; }
//   constexpr auto names(Tag<Ground>) { return std::array{"level", "free"}; }   // an enum's, in order
//   inline const char* invalid(const Sway& s) { return s.frames < 1 ? "a step lasts a frame" : nullptr; }
//
// A std::variant is one of its alternatives, told apart by the key each has as its `Name`:
// {"scene": "house"}; one without fields is written as its name alone. A key no field has is an
// error, unless it starts with "_" (a comment).
//
// Nothing here throws, as the web build aborts on a throw: the first thing wrong is the document's
// error, with the path to it. Bundled data that must be right goes through parse_or_throw().
#pragma once

#include <array>
#include <charconv>
#include <cstdint>
#include <initializer_list>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>
#include <tuple>
#include <type_traits>
#include <utility>
#include <variant>
#include <vector>

#include "enum_names.hpp"
#include "nlohmann/json.hpp"

namespace emerald::decode {

using Json = nlohmann::ordered_json;   // keeps the document's order

/// A number written in hex ("0x1d4", "1d4"): a metatile id, a character's code.
struct Hex {
    int value = 0;
    auto operator<=>(const Hex&) const = default;
};

template <class T, class M>
struct Field {
    const char* key;
    M T::*member;
    bool required;
};
template <class T, class M>
constexpr Field<T, M> required(const char* key, M T::*member) {
    return {key, member, true};
}
/// Keeps the member's default where the key is missing.
template <class T, class M>
constexpr Field<T, M> optional(const char* key, M T::*member) {
    return {key, member, false};
}
/// A key that is another program's to read.
struct Unread {
    const char* key;
};

/// An object in the order of the file, for where the first name for a value wins.
template <class V>
using Ordered = std::vector<std::pair<std::string, V>>;

class Reader {
public:
    /// Where a value is in the document.
    struct Path {
        const Path* in = nullptr;
        std::string_view key;
        std::string text() const {
            return in && !in->key.empty() ? in->text() + "." + std::string(key) : std::string(key);
        }
    };
    std::string error;

    void fail(const Path& at, const std::string& why) {
        if (error.empty()) error = at.text() + ": " + why;
    }

    template <class T>
    void read(const Json& j, T& out, const Path& at) {
        if constexpr (requires { decode_value(j, out); }) {
            if (!decode_value(j, out)) fail(at, "can't be " + j.dump());
        } else if constexpr (std::is_same_v<T, Json>) out = j;   // to read later
        else if constexpr (std::is_same_v<T, bool>) {
            if (j.is_boolean()) out = j.get<bool>();
            else fail(at, "is true or false");
        } else if constexpr (std::is_enum_v<T>) {
            const auto e = j.is_string() ? named<T>(j.get_ref<const std::string&>()) : std::nullopt;
            if (e) out = *e;
            else fail(at, "can't be " + j.dump());
        } else if constexpr (std::is_integral_v<T>) {
            if (j.is_number_integer() && std::in_range<T>(j.get<int64_t>())) out = j.get<T>();
            else fail(at, "is a whole number");
        } else if constexpr (std::is_floating_point_v<T>) {
            if (j.is_number()) out = j.get<T>();
            else fail(at, "is a number");
        } else if constexpr (std::is_same_v<T, std::string>) {
            if (j.is_string()) out = j.get<std::string>();
            else fail(at, "is a text");
        } else if constexpr (requires { fields(Tag<T>{}); }) read_struct(j, out, at);
        else read_container(j, out, at);
        if constexpr (requires { invalid(out); })
            if (const char* why = error.empty() ? invalid(out) : nullptr) fail(at, why);
    }

private:
    template <class T>
    void read_struct(const Json& j, T& out, const Path& at) {
        if (!j.is_object()) return fail(at, "is an object");
        size_t known = 0;
        auto field = [&](const auto& f) {
            const auto it = j.find(f.key);
            if constexpr (!std::is_same_v<std::decay_t<decltype(f)>, Unread>) {
                if (it != j.end()) read(*it, out.*f.member, {&at, f.key});
                else if (f.required) fail({&at, f.key}, "is missing");
            }
            known += it != j.end();
        };
        constexpr auto All = fields(Tag<T>{});
        std::apply([&](const auto&... f) { (field(f), ...); }, All);
        for (const auto& [key, v] : j.items()) known += key.starts_with('_');
        if (known == j.size()) return;
        auto has = [&](const std::string& key) {
            return std::apply([&](const auto&... f) { return ((key == f.key) || ...); }, All);
        };
        for (const auto& [key, v] : j.items())
            if (!key.starts_with('_') && !has(key)) fail({&at, key}, "is not a key here");
    }

    template <class T>
    void read_container(const Json& j, std::optional<T>& out, const Path& at) {
        read(j, out.emplace(), at);
    }
    template <class T>
    void read_container(const Json& j, std::vector<T>& out, const Path& at) {
        if (!j.is_array()) return fail(at, "is a list");
        out.clear();
        out.reserve(j.size());
        for (const auto& v : j) read(v, out.emplace_back(), at);
    }
    template <class V>
    void read_container(const Json& j, Ordered<V>& out, const Path& at) {
        if (!j.is_object()) return fail(at, "is an object");
        for (const auto& [name, v] : j.items()) read(v, out.emplace_back(name, V{}).second, {&at, name});
    }
    template <class T, size_t N>
    void read_container(const Json& j, std::array<T, N>& out, const Path& at) {
        if (!j.is_array() || j.size() != N) return fail(at, "is a list of " + std::to_string(N));
        for (size_t i = 0; i < N; i++) read(j[i], out[i], at);
    }
    template <class A, class B>
    void read_container(const Json& j, std::pair<A, B>& out, const Path& at) {
        if (!j.is_array() || j.size() != 2) return fail(at, "is a pair");
        read(j[0], out.first, at), read(j[1], out.second, at);
    }
    template <class... A>
    void read_container(const Json& j, std::variant<A...>& out, const Path& at) {
        if (!((j.is_string() ? j == A::Name : j.contains(A::Name)) + ... + 0)) return fail(at, "is none of its kinds");
        auto pick = [&]<class T>(Tag<T>) {
            if (j.is_string() ? j != T::Name : !j.contains(T::Name)) return false;
            read(j.is_string() ? Json::object() : j, out.template emplace<T>(), at);
            return true;
        };
        (pick(Tag<A>{}) || ...);
    }
    /// A map (an object by key) or a set (a list).
    template <class C>
    void read_container(const Json& j, C& out, const Path& at) {
        if constexpr (requires { typename C::mapped_type; }) {
            if (!j.is_object()) return fail(at, "is an object");
            for (const auto& [name, v] : j.items()) {
                typename C::key_type key{};
                read_key(name, key, {&at, name});
                read(v, out[key], {&at, name});
            }
        } else {
            if (!j.is_array()) return fail(at, "is a list");
            for (const auto& v : j) {
                typename C::key_type key{};
                read(v, key, at);
                out.insert(std::move(key));
            }
        }
    }
    template <class K>
    void read_key(const std::string& name, K& key, const Path& at) {
        if constexpr (std::is_same_v<K, std::string>) key = name;
        else if constexpr (std::is_integral_v<K>) {
            const auto end = name.data() + name.size();
            if (auto [to, bad] = std::from_chars(name.data(), end, key); bad != std::errc{} || to != end)
                fail(at, "is a whole number");
        } else read(Json(name), key, at);
    }
};

inline bool decode_value(const Json& j, Hex& out) {
    if (!j.is_string()) return false;
    std::string_view s = j.get_ref<const std::string&>();
    if (s.starts_with("0x")) s.remove_prefix(2);
    const auto [to, bad] = std::from_chars(s.data(), s.data() + s.size(), out.value, 16);
    return bad == std::errc{} && to == s.data() + s.size();
}

/// The text of a JSON file as a T; nothing if it isn't one, and `error` says why.
template <class T>
std::optional<T> parse(std::string_view text, std::string& error) {
    const Json root = Json::parse(text.begin(), text.end(), nullptr, false);
    if (root.is_discarded()) return error = "not JSON", std::nullopt;
    Reader reader;
    std::optional<T> out(std::in_place);
    reader.read(root, *out, {});
    if (reader.error.empty()) return out;
    error = reader.error;
    return std::nullopt;
}

/// The same for data compiled in, which `what` names: std::runtime_error if it isn't right.
template <class T>
T parse_or_throw(std::string_view text, const std::string& what) {
    std::string error;
    auto out = parse<T>(text, error);
    if (!out) throw std::runtime_error(what + ": " + error);
    return std::move(*out);
}

}  // namespace emerald::decode
