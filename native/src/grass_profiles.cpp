#include "grass_profiles.hpp"

#include <stdexcept>

#include "decode.hpp"

namespace emerald {

using decode::optional;
using decode::required;

constexpr auto fields(Tag<GrassEffect>) {
    using E = GrassEffect;
    return std::tuple{required("radius", &E::radius), optional("growth", &E::growth),
                      optional("moisture", &E::moisture), optional("wear", &E::wear), optional("path", &E::path)};
}
constexpr auto fields(Tag<GrassProfiles>) {
    using P = GrassProfiles;
    return std::tuple{required("ground", &P::ground), required("objects", &P::objects),
                      required("terrain", &P::terrain)};
}
const char* invalid(const GrassEffect& e) {
    auto within = [](float v, float least, float most) { return v >= least && v <= most; };
    return e.radius > 0 && e.radius <= 10 && within(e.growth, -1, 1) && within(e.moisture, -1, 1) &&
                   within(e.wear, 0, 1)
               ? nullptr
               : "is out of range";
}

namespace {
struct File {
    GrassProfiles grass_growth;
};
constexpr auto fields(Tag<File>) {
    return std::tuple{required("grass_growth", &File::grass_growth), decode::Unread{"looks"}};
}
}  // namespace

GrassProfiles GrassProfiles::parse(std::string_view text) {
    auto profiles = decode::parse_or_throw<File>(text, "ground looks").grass_growth;
    for (const char* key :
         {"canopy", "front", "back", "entrance", "approach", "freshwater", "coast", "wall", "lip", "boulder"})
        if (!profiles.terrain.contains(key)) throw std::runtime_error(std::string("missing grass profile: ") + key);
    return profiles;
}

const GrassEffect* GrassProfiles::match(const std::map<std::string, GrassEffect, std::less<>>& table,
                                        std::string_view name) {
    auto it = table.find(name);
    if (it == table.end()) it = table.find(name.substr(0, name.find('.')));
    return it == table.end() ? nullptr : &it->second;
}

}  // namespace emerald
