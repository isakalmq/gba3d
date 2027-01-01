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

#include <array>
#include <map>
#include <optional>
#include <set>
#include <string>
#include <string_view>
#include <unordered_map>
#include <utility>
#include <variant>
#include <vector>

#include "decode.hpp"
#include "map_grid.hpp"
#include "metatile_table.hpp"
#include "terrain_opening.hpp"

namespace emerald {

/// Where a cable is fastened to a model (a pylon's head, the wall of a cable car's station), and the
/// mesh of the cable, which lies along x from 0 to 1.
struct Fastening {
    std::array<float, 3> at{};   // from the model's origin: east, up and south
    std::string mesh;
};

/// How a model stands in its footprint (object_types.json "model").
struct Placement {
    std::pair<float, float> at{0.5f, 0.5f};   // where its origin stands, in tiles from the footprint's top-left
    /// The tile whose ground the model stands on, from the footprint's top-left: by default
    /// the bottom row (a building's door), under `at`.
    std::optional<std::pair<int, int>> ground_cell;
    float scale = 1, scale_jitter = 0;   // jitter: up to half of it more or less, per object
    float height_jitter = 0;             // additional relative variation along the vertical axis
    float nudge = 0;                     // up to half of it left or right, per object
    enum class Turn { None, Random };    // facing south, or any way (round things)
    Turn turn = Turn::None;
    bool flat = false;   // lies on the ground (a puddle), with no foot to shade the ground round

    std::optional<Fastening> cable;

    std::pair<int, int> ground(int width, int height) const;
};

// How a type is drawn in 3D: one of these. `Name` is the key that tells them apart in object_types.json.

/// Nothing is modelled yet: a crossed-out crate.
struct Crate {
    static constexpr const char* Name = "crate";
};
/// Nothing stands there to draw: only its ground matters (water the game walls off as plain ground),
/// or the terrain draws it (a boulder).
struct Undrawn {
    static constexpr const char* Name = "nothing";
};
/// A whole scene, under the views' assets ("overworld/pokemon_center").
struct SceneModel : Placement {
    static constexpr const char* Name = "scene";
    std::string scene;
};
/// Meshes of the views' kits ("nature/tree"), one picked per object.
struct PropModel : Placement {
    static constexpr const char* Name = "props";
    std::vector<std::string> props;
    float sways_from = 0;   // where the game sways it (Sway): the height its still foot ends, in tiles
};
/// A heap someone can hide in (ObjectInfo::buried): it is scattered as they jump out.
struct HeapModel : Placement {
    static constexpr const char* Name = "heap";
    std::string heap;
};
/// A kit that joins its neighbours (a fence), with one of six pieces per tile by the sides it joins.
struct KitModel {
    static constexpr const char* Name = "kit";
    std::string kit;
};
/// A kit drawn as one mesh per tile, turned to lie across the longer run of the kit through the
/// tile (a bridge's planks, modelled for a run east to west), and picked by the tile's edges where
/// the kit stops: `across` alone, or `across_<edges>` with those of n, e, s, w (as modelled, before
/// the turn) in that order. A pattern's `piece` picks a variant of it, `across_<piece>_<edges>` (the
/// half tile of planks at a dock's tip).
struct PlanksModel {
    static constexpr const char* Name = "planks";
    std::string planks, across;
    /// Turned with the run as above; else as modelled wherever it lies (a kit whose tileset
    /// draws which way each tile goes, told apart by `piece`).
    bool turned = true;
    std::string carries;   // a prop standing on its tile (a sign on a road's deck)
    /// On a bridge: the same tile's mesh (`waterline_<edges>`) laid at the surface of the water
    /// under it (where its posts meet the water). Empty: none.
    std::string waterline;
    /// On a bridge whose deck stands less than `low_clearance` tiles over the water under it (a
    /// bridge over a pond, at the land's level): this instead, and no waterline mesh. Empty:
    /// `across` whatever the height.
    std::string across_low;
    float low_clearance = 0;
};
/// How a thing afloat gives under people: one or more logs side by side, each a body of its own
/// that weight pushes down and that bobs back up.
struct Buoyancy {
    std::vector<float> offsets;   // how far each log lies from the middle, across, in tiles
    float girth = 0;              // a log's radius, in tiles
    float sink = 0;               // how far someone on it pushes it down, in tiles
    float tilt = 0;               // how steeply they tilt it standing at its end: tiles down for each tile along
    float bob = 1;                // how many times a second it bobs
    float damping = 0.4f;         // how soon that dies down: 0 never, 1 without bobbing at all
    bool operator==(const Buoyancy&) const = default;
};
/// Logs afloat, and the prop that has their meshes.
struct LogsModel : Buoyancy {
    static constexpr const char* Name = "logs";
    std::string logs;
};
using ObjectModel = std::variant<Crate, Undrawn, SceneModel, PropModel, HeapModel, KitModel, PlanksModel, LogsModel>;

/// How the game's own frames sway a plant in the wind: the same few steps over and over. A gust
/// passes over a field where neighbours are drawn with metatiles that run a step apart.
struct Sway {
    static constexpr size_t MaxSteps = 32;
    std::vector<std::string> types;   // the object types that sway so
    /// Where its top stands in each step, in pixels from upright: to the east and down the screen.
    std::vector<std::pair<float, float>> steps;
    int frames = 0;   // how long a step lasts
    /// The first metatile of each run of `variants`, every one a step later than the one before.
    std::vector<decode::Hex> runs;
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
    /// Overpass: a bridge people also pass under. The ground beside it carries on below, and
    /// the model stands on a deck with a height of its own (Heights::deck_at).
    /// Niche and Burrow: cut into a rock face, which stays the terrain's (`opening`).
    enum class Ground { Level, Free, Water, Shallow, Bridge, Boulder, Recess, Overpass, Niche, Burrow };
    Ground ground = Ground::Level;
    /// What a part of it found alone draws: a crate, nothing (a forest's edge, past the trunks), or it
    /// isn't a part of it at all but the terrain's.
    enum class Fragments { Crate, Hide, Terrain };
    Fragments fragments = Fragments::Crate;
    /// It is water people walk through (a puddle): their rings spread on it.
    bool wet = false;
    bool canopy = false;   // tree cover for the grass beneath it
    /// How far above its tiles' ground people stand on it, in tiles: halfway up a flight of
    /// stairs, whose tiles are the foot of the cliff they climb. 0 for most things.
    float stand_height = 0;
    /// A flight of stairs up north: where its risers stand, in tiles from each tile's south
    /// edge (more than 1: on the tile north of it). People step up at them. Empty: no stairs.
    std::vector<float> risers;
    /// Overpass only: people stand on it, on its deck (by default if its model is planks), and not
    /// only beside it as with a rail or a pillar.
    std::optional<bool> deck;
    /// Overpass only: what stands on one tile of the ground beside it (a wood's trees) stands
    /// under it too, as the ground does.
    bool objects_under = false;
    ObjectModel model;
    std::optional<Sway> sway;   // none: it stands still
    /// The type whose kit it is a tile of, joined to its neighbours as one of them.
    std::string joins;
    /// We know what it is (false for "unknown": blocked metatiles nobody has named yet); the
    /// 3D view draws a known type without a model as a green crate, an unknown one white.
    bool identified = true;

    template <class Model>
    const Model* drawn_as() const {
        return std::get_if<Model>(&model);
    }
    /// How its model stands in its footprint; nullptr for what fills its tiles or isn't modelled.
    const Placement* placement() const;
    /// Its model joins its neighbours', a tile at a time.
    bool connected() const { return drawn_as<KitModel>() || drawn_as<PlanksModel>(); }
    bool has_deck() const { return deck.value_or(ground == Ground::Overpass && drawn_as<PlanksModel>()); }
    Opening opening() const;
};

/// An object on the map: its type (after overrides) and footprint, in map coordinates.
struct ObjectInstance {
    std::string type;
    int x = 0, y = 0, width = 1, height = 1;   // top-left and size, in tiles
    bool mirrored = false;
    /// A tile of an object of several tiles that wasn't found whole: drawn as a crate, or not
    /// at all (ObjectType::fragments).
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
        std::vector<std::string> rows;    // the cells as the file writes them
        bool part = true; // false for what lies under another object's own metatiles: a lone one is still that object's
        const Cell& at(int i, int j) const { return cells[static_cast<size_t>(j) * width + i]; }
        /// Whether it is for a map of these tilesets.
        bool fits(const Tilesets& t) const;
        /// Whether its metatiles are at (bx, by) of the grid's buffer.
        bool drawn_at(const MapGrid& g, int bx, int by) const;
    };
    /// Another type for the objects at a map, or at one place on it.
    struct Override {
        std::string map;
        std::optional<std::pair<int, int>> at; // the object's top-left; none: anywhere on the map
        std::string type; // only objects of this type; empty: any
        std::string use;
    };
    /// A game's objects_<game>.json. Metatiles are listed by tileset.
    struct Table {
        std::vector<Pattern> patterns;
        MetatileTable<std::string> tiles; // the type a single tile draws
        MetatileSet empty; // plain ground the game blocks
        MetatileSet cables; // draw a cable
        MetatileTable<std::string> connection_limits; // the sides ("ENWS") a tile of a kit may join
        std::vector<Sway> sways;
        std::vector<Override> overrides;
    };

    /// Parses object_types.json and a game's objects_<game>.json, whose metatile ids from
    /// `metatiles_in_primary` on are the secondary tileset's (Tiles); throws
    /// std::runtime_error on a malformed table or a type the catalogue doesn't have.
    static ObjectMap parse(std::string_view types_json, std::string_view game_json, int metatiles_in_primary);

    const ObjectType* type(const std::string& name) const;
    const std::vector<Pattern>& patterns() const { return game_.patterns; }

    /// The type a metatile of the grid draws a part of, by its tileset: a pattern's cell or
    /// the single-tile table. nullptr for none. Buffer coordinates, the border outside.
    const std::string* part(const MapGrid& g, int bx, int by) const;

    /// Whether a metatile of the grid draws only plain ground ("empty"): the opening of a wood
    /// that is a door to the game has nothing to stand in it. Buffer coordinates.
    bool plain_ground(const MapGrid& g, int bx, int by) const {
        return tilesets(g).find(game_.empty, g.drawn_metatile(bx, by)) != nullptr;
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
    Table game_;
    MetatileTable<std::string> parts_; // the type of the pattern a metatile is a part of
    int metatiles_in_primary_ = 0;

    Tilesets tilesets(const MapGrid& g) const { return Tilesets::of(g, metatiles_in_primary_); }
    void check_types() const;
    void add_pattern(Pattern& p);
    void connect(const MapGrid& g, std::vector<ObjectInstance>& objects) const;
    const std::string& overridden(const std::string& map, int x, int y, const std::string& type) const;
};

} // namespace emerald
