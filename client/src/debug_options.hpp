// What the debug mode shows. The debug panel (F1, or the DBG button on a touch screen) sets
// them, and --debug turns the overlays on from the start. Purely visual: the views and the
// HUD read them, nothing in the game changes.
#pragma once

#include <optional>
#include <utility>

#include "data.hpp"

namespace gba3d {

/// What the tile layer colours each tile by (tile_facts.hpp).
enum class TileLayer { None, Collision, Elevation, Class, Height, Surface, Ground, Object };
constexpr int TileLayerCount = 8;

struct DebugOptions {
    /// The frame rate, the game's speed and what the renderer draws (DebugStats).
    bool stats = false;
    /// The status panel (Hud): mode, map, player, intents, menus, recent events.
    bool status = false;
    /// Each person's local id, in both views.
    bool npc_ids = false;
    /// The metatile grid over the GBA screen.
    bool grid = false;
    /// Optional landscape art on maps that provide it.
    bool scenery = true;
    /// A tap or click on a tile (GBA screen, 2D view, 3D view) shows what is known about it
    /// (TileInspector) instead of going to the game.
    bool inspector = false;
    /// The tile layer drawn over the GBA screen, the 2D view and the 3D terrain.
    TileLayer layer = TileLayer::None;
    /// A drag on the 3D view turns its camera around the player (instead of nothing).
    bool orbit = false;
    /// How far the 3D camera is turned from the game's view: round the player, clockwise seen
    /// from above, and tilted up (towards looking straight down) or down, in degrees.
    float camera_turn = 0, camera_tilt = 0;
    /// The weather the 3D view shows instead of the game's, to look at it anywhere.
    std::optional<emerald::WeatherKind> weather;
    /// The tile the inspector shows (map coordinates), once one was picked.
    std::optional<std::pair<int, int>> picked;
};

}  // namespace gba3d
