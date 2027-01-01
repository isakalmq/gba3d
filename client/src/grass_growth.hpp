// Environmental influences shared by grass, loose ground and rock. Distances are in tiles.
#pragma once

#include <cstdint>
#include <vector>

#include "grass_profiles.hpp"
#include "terrain.hpp"

namespace gba3d {

struct GrassSite {
    bool canopy = false, building = false, door = false, path = false, walkable = false, stairs = false;
    bool water = false, freshwater = false, open_sea = false;
    const emerald::GrassEffect* object = nullptr;
    const emerald::GrassEffect* ground[4] = {};
    float level = 0;
    enum class Rock { None, Wall, Lip, Boulder };
    Rock rock = Rock::None;

    void terrain(const emerald::TerrainTile& t) {
        using Surface = emerald::TerrainTile::Surface;
        using Role = emerald::SurfaceRole;
        level = t.ground_level();
        if (t.surface == Surface::Boulder) rock = Rock::Boulder;
        else if (t.role == Role::Lip) rock = Rock::Lip;
        else if (t.surface == Surface::Bank || t.role == Role::Face || t.role == Role::Corner) rock = Rock::Wall;
        water |= t.is_water() || t.waterline().has_value();
        open_sea |= t.sea_rock();
    }
};

/// Two stacked RGBA8 images, one pixel per tile. The first carries grass height, signed
/// moisture (128 neutral), traffic and proximity to water. The second carries canopy,
/// loose rock, fresh water and salt water separately. See ground.gdshaderinc.
std::vector<uint8_t> ground_environment(const std::vector<GrassSite>& sites, int width, int height,
                                        const emerald::GrassProfiles& profiles);

}  // namespace gba3d
