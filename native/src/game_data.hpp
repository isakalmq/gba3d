// The games' data files (native/data), compiled into the bridge library: parse one with
// Data::parse, a heights file with Heights::parse.
#pragma once

#include <string_view>

namespace emerald {

/// native/data/bpee.json: Pokémon Emerald (US), generated from the decomp by tools/gen_emerald_data.py.
extern const std::string_view bpee_json;
/// native/data/heights_bpee.json: every outdoor tile's height, solved by tools/heights/export.py.
extern const std::string_view bpee_heights_json;

}  // namespace emerald
