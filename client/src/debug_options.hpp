// What the debug mode shows. The debug panel (F1, or the DBG button on a touch screen) sets
// them, and --debug turns the overlays on from the start. Purely visual: the views and the
// HUD read them, nothing in the game changes.
#pragma once

namespace gba3d {

struct DebugOptions {
    /// The frame rate, the game's speed and what the renderer draws (DebugStats).
    bool stats = false;
    /// The status panel (Hud): mode, map, player, intents, menus, recent events.
    bool status = false;
    /// Each person's local id, in both views.
    bool npc_ids = false;
};

}  // namespace gba3d
