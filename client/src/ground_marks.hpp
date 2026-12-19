// How views draw the marks people leave (Snapshot::marks: footprints, tire tracks, ripples):
// where each lies, how strong it is now and how far its animation has got. Plain C++ (no
// Godot), so it can be tested on its own; WorldView3D draws the result.
#pragma once

#include "presentation.hpp"
#include "snapshot.hpp"

namespace gba3d {

struct MarkDraw {
    emerald::MarkKind kind = emerald::MarkKind::Footprints;
    /// The tile it lies on (tile coordinates, as tracks give them: the tile's middle is + 0.5).
    TileVec at;
    /// How strong it is, from 1 when it is made to 0 as the game removes it.
    float opacity = 1;
    /// How far through its life it is, 0 to 1.
    float progress = 0;
    /// Footprints: the way the walker went (emerald::Dir). Tire tracks: the edges of the tile
    /// the track joins, as bits (EdgeNorth...). Ripples: the picture the game shows
    /// (GroundMark::picture).
    int shape = 0;
    /// Ripples: the picture after it (-1 after the last), and how far toward it, 0 to 1.
    int next_shape = -1;
    float shape_blend = 0;
};

constexpr int EdgeNorth = 1, EdgeSouth = 2, EdgeWest = 4, EdgeEast = 8;

/// How to draw `m` `since` frames (0 to 1) after the snapshot that has it. Footprints and tire
/// tracks stay until the game starts to flicker them out (GroundMark::fade_from), then fade
/// away instead of flickering. A ripple shows the game's picture at full strength, on the tile
/// of whoever made it: the game puts it at their feet, a little below the tile's middle on its
/// screen.
MarkDraw mark_draw(const emerald::GroundMark& m, float since);

}  // namespace gba3d
