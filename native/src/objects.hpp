// What stands on the map: trees, signs, flower beds, buildings, fences, ... as objects of
// named types, each with the model that dresses it in 3D (docs/objects.md).
//
// Two tables, both data:
//   object_types.json   the types, for any game: a type's model and how it stands in its
//                       footprint. A type with no model yet is drawn as a crossed-out crate.
//   objects_<game>.json which metatiles draw which type: patterns (an object of several
//                       tiles, found by its whole block of metatiles), single tiles, and
//                       location overrides that draw another type at one map or one place.
// A map has only metatile ids, so the ids in the game's table are what makes an object; the
// views ask find() for the objects in the map buffer and place each type's model.
#pragma once

#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>
#include <utility>
#include <vector>

#include "map_grid.hpp"
#include "terrain_opening.hpp"

namespace emerald {

/// How a type's model stands in its footprint (object_types.json "model").
struct ObjectModel {
    std::vector<std::string> props;   // meshes of the views' kits ("nature/tree"); one picked per object
    std::string scene;                // or a whole scene, under the views' assets ("overworld/pokemon_center")
    float at_x = 0.5f, at_z = 0.5f;   // where the model's origin stands, in tiles from the footprint's top-left
    /// The tile whose ground the model stands on, from the footprint's top-left: by default
    /// the bottom row (a building's door), under at_x.
    std::optional<std::pair<int, int>> ground_cell;
    float scale = 1, scale_jitter = 0;   // jitter: up to half of it more or less, per object
    float height_jitter = 0;             // additional relative variation along the vertical axis
    float nudge = 0;                      // up to half of it left or right, per object
    bool connected = false;              // a kit with pieces chosen by cardinal neighbours
    /// A connected kit drawn as one mesh per tile instead of its six pieces, turned to lie
    /// across the longer run of the kit through the tile (a bridge's planks, modelled for a run
    /// east to west), and picked by the tile's edges where the kit stops: `across` alone, or
    /// `across_<edges>` with those of n, e, s, w (as modelled, before the turn) in that order.
    /// A pattern's `piece` picks a variant of it, `across_<piece>_<edges>` (the half tile of
    /// planks at a dock's tip). Empty: the six pieces.
    std::string across;
    /// Turned with the run as above; else as modelled wherever it lies (a kit whose tileset
    /// draws which way each tile goes, told apart by `piece`).
    bool turned = true;
    std::string carries;   // a prop standing on a kit's tile (a sign on a road's deck)
    /// With `across`, on a bridge: the same tile's mesh (`waterline_<edges>`) laid at the
    /// surface of the water under it (where its posts meet the water). Empty: none.
    std::string waterline;
    /// With `across`, on a bridge whose deck stands less than `low_clearance` tiles over the
    /// water under it (a bridge over a pond, at the land's level): `across_low` instead, and
    /// no waterline mesh. Empty: `across` whatever the height.
    std::string across_low;
    float low_clearance = 0;
    bool random_turn = false;             // turned at random (round things); else facing south
    bool flat = false;                    // lies on the ground (a puddle), with no foot to shade the ground round
    float sways_from = 0;                 // where the game sways it (Sway): the height its still foot ends, in tiles

    /// Where a cable is fastened to it (a pylon's head, the wall of a cable car's station), and the
    /// mesh of the cable, which lies along x from 0 to 1.
    struct Fastening {
        float x = 0, up = 0, z = 0;   // from the model's origin
        std::string mesh;
    };
    std::optional<Fastening> cable;

    std::pair<int, int> ground(int width, int height) const;
};

/// How a thing afloat gives under people (ObjectType::buoyancy): one or more logs side by side,
/// each a body of its own that weight pushes down and that bobs back up.
struct Buoyancy {
    std::vector<float> logs;   // how far each log lies from the middle, across, in tiles
    float girth = 0;           // a log's radius, in tiles
    float sink = 0;            // how far someone on it pushes it down, in tiles
    float tilt = 0;            // how steeply they tilt it standing at its end: tiles down for each tile along
    float bob = 1;             // how many times a second it bobs
    float damping = 0.4f;      // how soon that dies down: 0 never, 1 without bobbing at all
    bool operator==(const Buoyancy&) const = default;
};

/// How the game's own frames sway a plant in the wind: the same few steps over and over. A gust
/// passes over a field where neighbours are drawn with metatiles that run a step apart.
struct Sway {
    static constexpr size_t MaxSteps = 32;
    /// Where its top stands in each step, in pixels from upright: to the east and down the screen.
    std::vector<std::pair<float, float>> steps;
    int frames = 0;           // how long a step lasts
    /// The first metatile of each run of `variants`, every one a step later than the one before.
    std::vector<int> runs;
    int variants = 1;
    /// How many steps later than the first of its run a metatile is; 0 outside the runs.
    int later(int metatile) const;
    bool operator==(const Sway&) const = default;
};

struct ObjectType {
    std::string name, label;
    /// Level: its tiles stay level ground. Free: the terrain shapes them (trees on a slope).
    /// Water and Shallow: draw the water the object stands in. Bridge: water follows the
    /// adjacent water level while the model stands at the tile's own height.
    /// Recess: continue the cliff along the tile edges with a level opening to the south.
    /// Cliff: cut into a rock face, which stays the terrain's (`opening`).
    /// Overpass: a bridge people also pass under. The ground beside it carries on below, and
    /// the model stands on a deck with a height of its own (Heights::deck_at).
    enum class Ground { Level, Free, Water, Shallow, Bridge, Boulder, Recess, Overpass, Cliff };
    Ground ground = Ground::Level;
    /// Cliff only: what the terrain cuts into its face.
    Opening opening = Opening::None;
    /// A part of it found alone (a forest's edge, past the trunks) draws nothing; else a crate.
    bool hide_fragments = false;
    /// It is water people walk through (a puddle): their rings spread on it.
    bool wet = false;
    bool canopy = false;   // tree cover for the grass beneath it
    /// A heap someone can hide in (ObjectInfo::buried): it is scattered as they jump out.
    bool scatters = false;
    /// How far above its tiles' ground people stand on it, in tiles: halfway up a flight of
    /// stairs, whose tiles are the foot of the cliff they climb. 0 for most things.
    float stand_height = 0;
    /// A flight of stairs up north: where its risers stand, in tiles from each tile's south
    /// edge (more than 1: on the tile north of it). People step up at them. Empty: no stairs.
    std::vector<float> risers;
    /// Overpass only: people stand on it, on its deck (by default if its model is a connected
    /// kit), and not only beside it as with a rail or a pillar.
    bool deck = false;
    /// Overpass only: what stands on one tile of the ground beside it (a wood's trees) stands
    /// under it too, as the ground does.
    bool objects_under = false;
    std::optional<ObjectModel> model;   // none yet: a crate
    std::optional<Sway> sway;           // none: it stands still
    std::optional<Buoyancy> buoyancy;   // none: it doesn't give under people
    /// Nothing stands there to draw, model or crate: only its ground matters (water the game
    /// walls off as plain ground).
    bool drawn = true;
    /// The type whose kit it is a tile of, joined to its neighbours as one of them.
    std::string joins;
    /// We know what it is (false for "unknown": blocked metatiles nobody has named yet); the
    /// 3D view draws a known type without a model as a green crate, an unknown one white.
    bool identified = true;
};

/// An object on the map: its type (after overrides) and footprint, in map coordinates.
struct ObjectInstance {
    std::string type;
    int x = 0, y = 0, width = 1, height = 1;   // top-left and size, in tiles
    bool mirrored = false;
    /// A tile of an object of several tiles that wasn't found whole: drawn as a crate, or not
    /// at all (ObjectType::hide_fragments).
    bool fragment = false;
    std::string mapped;   // the type the game's table gives it, before overrides

    // Tile edges joined to adjacent objects of the same kit, counterclockwise from east.
    enum Edge { East = 1, North = 2, West = 4, South = 8 };
    unsigned connections = 0;

    std::string piece{};   // its part of a patch put together from tiles ("nw" of a puddle): Pattern::piece

    bool covers(int tx, int ty) const { return tx >= x && ty >= y && tx < x + width && ty < y + height; }
    bool operator==(const ObjectInstance&) const = default;
};

/// A cable from one object to the next, by their places in ObjectMap::find's list, or off to where its
/// drawing ends: `east` and `south` of the object, in tiles.
struct CableSpan {
    size_t from = 0;
    std::optional<size_t> to;
    float east = 0, south = 0;
    bool operator==(const CableSpan&) const = default;
};

class ObjectMap {
public:
    /// An object of several tiles, found where its whole block of metatiles is.
    struct Pattern {
        struct Cell {
            std::vector<int> ids;   // metatile ids; empty: any
            bool required = true;   // else any metatile matches, but ids are still its parts
        };
        std::string type;
        std::string primary, secondary;   // tilesets it is for (empty: any)
        int width = 0, height = 0;
        std::vector<Cell> cells;          // row-major, top row first
        bool mirrored = false;
        std::string piece;                // the mesh of the type's props that draws it; empty: the props as named
        const Cell& at(int i, int j) const { return cells[static_cast<size_t>(j) * width + i]; }
    };
    /// Another type for the objects at a map, or at one place on it.
    struct Override {
        std::string map;
        std::optional<std::pair<int, int>> at;   // the object's top-left; none: anywhere on the map
        std::string type;                        // only objects of this type; empty: any
        std::string use;
    };

    /// Parses object_types.json and a game's objects_<game>.json, whose metatile ids from
    /// `metatiles_in_primary` on are the secondary tileset's (Tiles); throws
    /// std::runtime_error (or nlohmann's errors) on a malformed table or a type the catalogue
    /// doesn't have.
    static ObjectMap parse(std::string_view types_json, std::string_view game_json, int metatiles_in_primary);

    const ObjectType* type(const std::string& name) const;
    const std::unordered_map<std::string, ObjectType>& types() const { return types_; }
    const std::vector<Pattern>& patterns() const { return patterns_; }
    const std::vector<Override>& overrides() const { return overrides_; }

    /// The type a metatile of the grid draws a part of, by its tileset: a pattern's cell or
    /// the single-tile table. nullptr for none. Buffer coordinates, the border outside.
    const std::string* part(const MapGrid& g, int bx, int by) const;

    /// Whether a metatile of the grid draws only plain ground ("empty"): the opening of a wood
    /// that is a door to the game has nothing to stand in it. Buffer coordinates.
    bool plain_ground(const MapGrid& g, int bx, int by) const {
        return lookup(empty_, g, g.drawn_metatile(bx, by)) != nullptr;
    }

    /// The objects in the map buffer and, past it, in the border block the game draws there,
    /// out to `margin` tiles: whole patterns first, then single tiles and the parts of
    /// patterns found alone (blocked ones), never on an empty metatile. Overrides for `map` (a map name, without MAP_)
    /// apply to the objects whose top-left is on it. Map coordinates.
    std::vector<ObjectInstance> find(const MapGrid& g, const std::string& map, int margin = 0) const;

    /// The cables between `objects` (what find() returned): each object with a fastening is joined to those
    /// that the metatiles drawing a cable (the table's "cables") lead to. A cable that leads to no other
    /// object, off the map's edge, goes as far as it is drawn.
    std::vector<CableSpan> cables(const MapGrid& g, const std::vector<ObjectInstance>& objects) const;

private:
    std::unordered_map<std::string, ObjectType> types_;
    std::vector<Pattern> patterns_;
    /// tileset -> metatile id -> type: single tiles, then pattern parts (parts_); empty_
    /// and cables_ map their metatiles to ""
    std::unordered_map<std::string, std::unordered_map<int, std::string>> tiles_, parts_, connection_limits_, empty_,
        cables_;
    std::vector<Override> overrides_;
    int metatiles_in_primary_ = 0;

    const std::string* lookup(const std::unordered_map<std::string, std::unordered_map<int, std::string>>& table,
                              const MapGrid& g, int mt) const;
    const std::string& overridden(const std::string& map, int x, int y, const std::string& type) const;
};

} // namespace emerald
