// What the debug mode shows. The debug panel (F1, or the DBG button on a touch screen) sets
// them, and --debug turns the overlays on from the start. Purely visual: the views and the
// HUD read them, nothing in the game changes.
#pragma once

#include <optional>
#include <utility>

namespace gba3d {

struct DebugOptions {
    /// The frame rate, the game's speed and what the renderer draws (DebugStats).
    bool stats = false;
    /// The status panel (Hud): mode, map, player, intents, menus, recent events.
    bool status = false;
    /// Each person's local id, in both views.
    bool npc_ids = false;
    /// The metatile grid over the GBA screen.
    bool grid = false;
    /// A tap or click on a tile (GBA screen, 2D view, 3D view) shows what is known about it
    /// (TileInspector) instead of going to the game.
    bool inspector = false;
    /// The tile the inspector shows (map coordinates), once one was picked.
    std::optional<std::pair<int, int>> picked;
};

}  // namespace gba3d
