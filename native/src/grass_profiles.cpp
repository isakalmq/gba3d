#include "grass_profiles.hpp"

#include <stdexcept>

#include "nlohmann/json.hpp"

namespace emerald {

GrassProfiles GrassProfiles::parse(std::string_view text) {
    auto root = nlohmann::json::parse(text);
    const auto& profiles = root.at("grass_growth");
    GrassProfiles result;
    auto read = [&](const char* group, auto& table) {
        for (const auto& [key, values] : profiles.at(group).items()) {
            auto& e = table[key];
            e.radius = values.at("radius").get<float>();
            e.growth = values.value("growth", 0.f);
            e.moisture = values.value("moisture", 0.f);
            e.wear = values.value("wear", 0.f);
            e.path = values.value("path", false);
            if (e.radius <= 0 || e.radius > 10 || e.growth < -1 || e.growth > 1 || e.moisture < -1 || e.moisture > 1 ||
                e.wear < 0 || e.wear > 1)
                throw std::runtime_error("invalid grass growth settings for " + key);
        }
    };
    read("ground", result.ground);
    read("objects", result.objects);
    read("terrain", result.terrain);
    for (const char* key :
         {"canopy", "front", "back", "entrance", "approach", "freshwater", "coast", "wall", "lip", "boulder"})
        if (!result.terrain.contains(key)) throw std::runtime_error(std::string("missing grass profile: ") + key);
    return result;
}

const GrassEffect* GrassProfiles::match(const std::map<std::string, GrassEffect, std::less<>>& table,
                                        std::string_view name) {
    auto it = table.find(name);
    if (it == table.end()) it = table.find(name.substr(0, name.find('.')));
    return it == table.end() ? nullptr : &it->second;
}

}  // namespace emerald
