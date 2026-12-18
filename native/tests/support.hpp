// doctest, and how it prints the bridge's values in failed checks.
#pragma once

#include <ostream>
#include <string>
#include <tuple>
#include <utility>
#include <vector>

#include "doctest/doctest.h"
#include "controller.hpp"
#include "map_features.hpp"
#include "snapshot.hpp"

namespace emerald {
inline std::ostream& operator<<(std::ostream& o, Mode m) { return o << mode_name(m); }
inline std::ostream& operator<<(std::ostream& o, Dir d) {
    const char* names[] = {"None", "South", "North", "West", "East"};
    return o << names[static_cast<int>(d)];
}
inline std::ostream& operator<<(std::ostream& o, IntentStatus s) {
    const char* names[] = {"Queued", "Running", "Done", "Aborted"};
    return o << names[static_cast<int>(s)];
}
inline std::ostream& operator<<(std::ostream& o, const MapFeature& f) {
    return o << "{kind " << static_cast<int>(f.kind) << " at (" << f.x << "," << f.y << ")" << " facing " << f.facing
             << " ledge " << static_cast<int>(f.ledge) << "}";
}
}  // namespace emerald

namespace doctest {
template <typename A, typename B>
struct StringMaker<std::pair<A, B>> {
    static String convert(const std::pair<A, B>& p) {
        return String("(") + toString(p.first) + ", " + toString(p.second) + ")";
    }
};
template <typename... T>
struct StringMaker<std::tuple<T...>> {
    static String convert(const std::tuple<T...>& t) {
        String s = "(";
        std::apply(
            [&](const auto&... v) {
                bool first = true;
                ((s += (first ? "" : ", "), s += toString(v), first = false), ...);
            },
            t);
        return s + ")";
    }
};
template <typename T>
struct StringMaker<std::vector<T>> {
    static String convert(const std::vector<T>& v) {
        String s = "[";
        for (size_t i = 0; i < v.size(); i++) s += (i ? ", " : "") + toString(v[i]);
        return s + "]";
    }
};
}  // namespace doctest
