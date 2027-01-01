// The names an enum's values have in data files and logs. An enum lists them once, in order, next
// to its definition:
//
//   constexpr auto names(Tag<Mode>) { return std::array{"overworld", "script"}; }
#pragma once

#include <array>
#include <cstddef>
#include <optional>
#include <string_view>

namespace emerald {

template <class T>
struct Tag {};

template <class E>
constexpr const char* name_of(E e) {
    return names(Tag<E>{})[static_cast<size_t>(e)];
}
template <class E>
constexpr std::optional<E> named(std::string_view name) {
    constexpr auto All = names(Tag<E>{});
    for (size_t i = 0; i < All.size(); i++)
        if (name == All[i]) return static_cast<E>(i);
    return std::nullopt;
}

}  // namespace emerald
