// The games' data files (native/data), compiled into the bridge library: parse one with
// Data::parse, a heights file with Heights::parse.
#pragma once

#include <string_view>

namespace emerald {

/// native/data/bpee.json: Pokémon Emerald (US), generated from the decomp by tools/gen_emerald_data.py.
extern const std::string_view bpee_json;
/// native/data/heights_bpee.json: every outdoor tile's height, solved by tools/heights/export.py.
extern const std::string_view bpee_heights_json;
/// native/data/tiles_bpee.json: what Emerald's tiles mean (behavior classes, grass tufts), by hand.
extern const std::string_view bpee_tiles_json;
/// native/data/object_types.json: the object types the views know, for any game (docs/objects.md).
extern const std::string_view object_types_json;
/// native/data/objects_bpee.json: which of Emerald's metatiles draw which object type.
extern const std::string_view bpee_objects_json;
/// native/data/ground_looks.json: how the views draw each ground class, for any game.
extern const std::string_view ground_looks_json;

}  // namespace emerald
