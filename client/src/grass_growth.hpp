// A visual estimate of how much grass grows between mowing and foot traffic.
// All distances are in map tiles. The result is a linearly filtered RG8 texture.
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

/// Two bytes a tile: how long the grass is, and how moist the ground.
std::vector<uint8_t> grass_growth(const std::vector<GrassSite>& sites, int width, int height,
                                  const emerald::GrassProfiles& profiles);

}  // namespace gba3d
