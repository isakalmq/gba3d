// Renders maps in 3D, offline, for the map viewer (tools/mapviewer): each map's grid is
// built from the ROM's map data the way the game builds it when the map loads
// (GridReader::load), shown with WorldView3D's own ground, terrain and props, and drawn
// through an orthographic camera:
//  - game: as the GBA shows it, from the south, where a tile's top and a one-tile cliff are
//    both square (45° down, the picture stretched √2 upwards), at 32 px a tile (2x the GBA's);
//  - se, sw, ne, nw: a 2:1 dimetric projection (30° down, turned 45°) from each side.
// No game runs: there are no people, and what map scripts change once a map is loaded
// isn't there.
//
//   godot --path godot -- --render-maps OUT --rom build/emerald.gba [--maps NAME,NAME]
//         [--views game,se,sw,ne,nw] [--scale 24]   (pixels per unit: a level tile is 34 x 17)
//
// writes OUT/<group>_<num>_<view>.png (transparent background) and OUT/<group>_<num>.json,
// which says how world positions map to pixels in each image ("views") and how high each
// tile's ground stands ("ground", row by row), so a viewer can tell which tile is where.
// Needs a display (on a server, run it under xvfb-run).
#pragma once

#include <map>
#include <memory>
#include <string>
#include <vector>

#include <godot_cpp/classes/node.hpp>
#include <godot_cpp/classes/sub_viewport.hpp>

#include "games.hpp"
#include "map_grid.hpp"
#include "memory.hpp"

namespace gba3d {

class WorldView3D;


class MapRenderer : public godot::Node {
    GDCLASS(MapRenderer, godot::Node)

public:
    /// The command line's options (render-maps, rom, maps, views, scale); false, having
    /// printed why, if they can't be used.
    bool configure(const std::map<std::string, std::string>& args);

    void _ready() override;
    void _process(double delta) override;

protected:
    static void _bind_methods() {}

private:
    struct Job {
        int group = 0, num = 0;
        std::string name;
    };
    struct View {
        std::string name;
        float yaw_deg;         // where the camera stands, round from the south (+Z), towards the east
        float elevation_deg;   // how far down it looks
        float stretch;         // how much taller than wide the picture's pixels are drawn
        float scale;           // pixels per world unit across
    };
    void start_map();
    void frame_view();
    void save_view();
    void finish_map();

    std::string out_;
    float scale_ = 24.f;   // pixels per world unit across the picture: a level tile is 1.4 scale wide
    std::vector<Job> jobs_;
    std::vector<View> views_;
    std::unique_ptr<emerald::RomImage> rom_;
    const emerald::Game* game_ = nullptr;   // the ROM's, by its game code
    std::unique_ptr<emerald::GridReader> reader_;
    size_t job_ = 0, view_ = 0;
    godot::Vector2i image_size_;   // the current view's picture
    int map_w_ = 0, map_h_ = 0;   // the current map's size
    std::vector<float> ground_;   // and each of its tiles' ground height, row by row
    int wait_ = 0;
    bool started_ = false;
    std::string sidecar_;   // the current map's JSON, its views so far
    godot::SubViewport* viewport_ = nullptr;
    WorldView3D* world_ = nullptr;
};

}  // namespace gba3d
