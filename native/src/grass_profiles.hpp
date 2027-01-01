#pragma once

#include <map>
#include <string>
#include <string_view>

namespace emerald {

/// How a feature affects nearby lawns, from ground_looks.json. Growth and
/// moisture are signed changes, wear is the fraction of height lost to traffic.
struct GrassEffect {
    float radius = 0, growth = 0, moisture = 0, wear = 0;
    bool path = false;
};

struct GrassProfiles {
    std::map<std::string, GrassEffect, std::less<>> ground, objects, terrain;
    static GrassProfiles parse(std::string_view text);
    /// A named class takes precedence over its family.
    static const GrassEffect* match(const std::map<std::string, GrassEffect, std::less<>>& table,
                                    std::string_view name);
};

}  // namespace emerald
