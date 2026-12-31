#include "ground_materials.hpp"

#include <algorithm>
#include <cmath>
#include <utility>

using namespace emerald;

namespace gba3d {
namespace {

uint8_t byte(float v) { return static_cast<uint8_t>(std::lround(std::clamp(v, 0.f, 1.f) * 255)); }

}  // namespace

void prepare_ground_materials(WorldPlan& plan, const Game& game, const TerrainMap& facts, TerrainPlan& ground) {
    auto& tin = plan.terrain_input;
    const auto& heights = game.heights;
    if (heights.ground_classes.empty()) return;
    plan.ground_textures = true;
    const int qw = 2 * tin.width, qh = 2 * tin.height;
    tin.crisp.reserve(ground.ground.size());
    tin.ground.resize(ground.ground.size());
    for (int cls : ground.ground) tin.crisp.push_back(cls >= 0 && game.ground_looks[static_cast<size_t>(cls)].crisp);
    auto look_colour = [&](int cls) {
        const auto& own = game.ground_looks[static_cast<size_t>(cls)].colour;
        return own ? *own : heights.ground_classes[static_cast<size_t>(cls)].colour;
    };
    const auto& classes = heights.ground_classes;
    auto lawn = std::find_if(classes.begin(), classes.end(), [](const GroundClass& c) { return c.name == "grass"; });
    auto setts = std::find_if(game.ground_looks.begin(), game.ground_looks.end(),
                              [](const GroundLook& look) { return look.pattern == GroundLook::Pattern::DiamondSetts; });
    const int sett_class = setts == game.ground_looks.end() || lawn == classes.end()
                               ? -1
                               : static_cast<int>(setts - game.ground_looks.begin());
    Colour lawn_colour{};
    if (sett_class >= 0) {
        lawn_colour = look_colour(static_cast<int>(lawn - classes.begin()));
        auto stone = look_colour(sett_class);
        plan.sett_tint = {stone.r - lawn_colour.r, stone.g - lawn_colour.g, stone.b - lawn_colour.b};
    }
    auto base_colour = [&](int cls) { return cls == sett_class ? lawn_colour : look_colour(cls); };
    const GroundLook plain;
    auto textures = [&](const std::vector<int>& cells, bool keep, std::vector<uint8_t>& rgba,
                        std::vector<uint8_t>& coverage) {
        rgba.resize(cells.size() * 4);
        coverage.resize(cells.size() * 4);
        for (int qy = 0; qy < qh; qy++)
            for (int qx = 0; qx < qw; qx++) {
                size_t i = static_cast<size_t>(qy) * qw + qx;
                int cls = cells[i];
                const auto& look = cls >= 0 ? game.ground_looks[static_cast<size_t>(cls)] : plain;
                Colour c =
                    cls >= 0 ? base_colour(cls) : tin.tiles[static_cast<size_t>(qy / 2) * tin.width + qx / 2].top;
                if (keep) tin.ground[i] = c;
                rgba[4 * i] = byte(c.r);
                rgba[4 * i + 1] = byte(c.g);
                rgba[4 * i + 2] = byte(c.b);
                rgba[4 * i + 3] = static_cast<uint8_t>(look.pattern);
                if (look.pattern == GroundLook::Pattern::Cobbles)
                    rgba[4 * i + 3] = static_cast<uint8_t>(
                        FirstGroundPiece + static_cast<int>(ground_piece(cells, qw, qh, qx, qy, classes)));
                coverage[4 * i] = byte(look.lawn);
                coverage[4 * i + 1] = byte(look.sand);
                coverage[4 * i + 2] = byte(look.litter);
                coverage[4 * i + 3] = byte(look.stones);
            }
    };
    textures(ground.ground, true, plan.ground_rgba, plan.ground_coverage);
    plan.ground_palette = ground_palette(game.ground_looks, base_colour, plan.palette_width);
    // The water draws a gentle coast's land where it reaches into the water tiles
    // (Shoreline): its ground is the land's, carried out over the water.
    if (plan.water) {
        if (auto land = shore_ground(facts, ground); !land.empty()) {
            textures(land, false, plan.shore_rgba, plan.shore_coverage);
            plan.shore_cells = std::move(land);
        } else {
            plan.shore_rgba = plan.ground_rgba;
            plan.shore_coverage = plan.ground_coverage;
            plan.shore_cells = ground.ground;
        }
    }
    plan.ground_cells = std::move(ground.ground);
}

void prepare_ground_edges(WorldPlan& plan, const Game& game, int x0, int y0, const WorldPlan* previous) {
    const auto& tin = plan.terrain_input;
    const auto& heights = game.heights;
    const auto& heights_map = plan.ground.map();
    if (!plan.ground_textures) return;
    const WorldPlan* same = previous && previous->terrain_mesh == plan.terrain_mesh ? previous : nullptr;
    std::vector<float> levels;
    auto edges = [&](const std::vector<int>& input) {
        if (same && same->ground_cells == input) return same->ground_edges;
        if (same && same->shore_cells == input) return same->shore_edges;
        if (levels.empty()) {
            levels.reserve(tin.tiles.size());
            for (const auto& t : tin.tiles) levels.push_back(t.height);
        }
        auto cells = input;
        // The half of a cliff's tile toward the higher ground is that ground's rim: a line
        // on the level of the cliff's foot has no part there.
        for (size_t i = 0; i < cells.size(); i++) {
            const int qx = static_cast<int>(i) % (2 * tin.width), qy = static_cast<int>(i) / (2 * tin.width);
            const int x = qx / 2, y = qy / 2, dx = qx % 2 ? 1 : -1, dy = qy % 2 ? 1 : -1;
            const auto& t = tin.at(x, y);
            if (!t.shaped()) continue;
            for (auto [i2, j2] : {std::pair{x + dx, y}, {x, y + dy}, {x + dx, y + dy}})
                if (tin.at(i2, j2).height > t.height) cells[i] = -1;
        }
        auto outline = [&](int x, int y) { return heights.outline_at(heights_map, x + x0, y + y0); };
        return ground_edges(tin.width, tin.height, cells, levels, outline, game.ground_looks);
    };
    plan.ground_edges = edges(plan.ground_cells);
    if (plan.shore_cells == plan.ground_cells) plan.shore_edges = plan.ground_edges;
    else if (!plan.shore_cells.empty()) plan.shore_edges = edges(plan.shore_cells);
}

}  // namespace gba3d
