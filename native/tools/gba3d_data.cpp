// gba3d-data: the bridge's readings of a game's data for the Python tools, so they share the
// bridge's code instead of keeping a copy of it (tools/mapviewer/bridge.py runs it).
//
//   gba3d-data maps ROM      every map the ROM has, read as GridReader::load reads it: its
//                            header, size, blocks, behaviours, border and tilesets, and the
//                            metatile attributes of each pair of tilesets, as JSON on stdout
//   gba3d-data objects ROM   what stands on every map, as ObjectMap::find reads it: each whole
//                            object whose top-left tile is on the map, and the map's layout
//   gba3d-data fill-ground   fill_ground() (heights.hpp) on the JSON on stdin:
//                            {"width", "height", "classes": [{"name", "fill_last"}], "cells"}
//                            with -1 for unknown cells; prints {"cells": [...]}
//
// Errors go to stderr with exit status 1. No exceptions: JSON is parsed without them.
#include <cstdio>
#include <fstream>
#include <iostream>
#include <iterator>
#include <optional>
#include <sstream>
#include <string>
#include <vector>

#include "game.hpp"
#include "heights.hpp"
#include "map_grid.hpp"
#include "memory.hpp"
#include "nlohmann/json.hpp"

using namespace emerald;
using Json = nlohmann::ordered_json;

namespace {

int fail(const std::string& why) {
    std::cerr << "gba3d-data: " << why << "\n";
    return 1;
}

std::string hex(uint32_t v) {
    char buf[16];
    std::snprintf(buf, sizeof buf, "0x%08X", v);
    return buf;
}

/// The ROM at a path, and the game it is of; none, having said why, if it can't be used.
struct OpenRom {
    RomImage image;
    const Game* game = nullptr;
};
std::optional<OpenRom> open_rom(const char* path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) {
        fail(std::string("can't read ") + path);
        return std::nullopt;
    }
    OpenRom rom{RomImage(std::vector<uint8_t>(std::istreambuf_iterator<char>(f), {}))};
    const std::string code = Game::code_in(rom.image);
    rom.game = Game::find(code);
    if (rom.game) return rom;
    fail("no game files for game code \"" + code + "\"");
    return std::nullopt;
}

/// The name the game shows for a map's place, such as "ROUTE 104" for the houses on it too.
std::string section_name(const Data& data, int section) {
    const auto at = static_cast<size_t>(section);
    return at < data.map_sections.size() ? data.map_sections[at] : "MAPSEC_" + std::to_string(section);
}

int objects(const char* path) {
    auto opened = open_rom(path);
    if (!opened) return 1;
    auto& [rom, game] = *opened;
    GridReader reader(game->data);
    Json out = {{"game_code", game->code}, {"maps", Json::array()}};
    for (const auto& [id, name] : game->data.maps) {
        auto [group, num] = id;
        auto header = reader.header(rom, group, num);
        auto grid = header ? reader.load(rom, group, num) : std::nullopt;
        rom.clear_error();
        if (!grid) continue;
        auto [w, h] = grid->map_bounds();
        Json found = Json::array();
        for (const auto& o : game->objects.find(*grid, name)) {
            if (o.fragment || o.x < 0 || o.y < 0 || o.x >= w || o.y >= h) continue;
            found.push_back({{"type", o.type},
                             {"x", o.x},
                             {"y", o.y},
                             {"width", o.width},
                             {"height", o.height},
                             {"mirrored", o.mirrored},
                             {"piece", o.piece}});
        }
        out["maps"].push_back({{"group", group},
                               {"num", num},
                               {"name", name},
                               {"section", section_name(game->data, header->section)},
                               {"map_type", header->map_type},
                               {"layout", header->layout},
                               {"width", w},
                               {"height", h},
                               {"objects", found}});
    }
    std::cout << out.dump() << "\n";
    return 0;
}

int maps(const char* path) {
    auto opened = open_rom(path);
    if (!opened) return 1;
    auto& [rom, game] = *opened;
    const Data& d = game->data;
    GridReader reader(d);
    Json out = {{"game_code", game->code}, {"maps", Json::array()}, {"attributes", Json::object()}};
    for (const auto& [id, name] : d.maps) {
        auto [group, num] = id;
        auto header = reader.header(rom, group, num);
        auto grid = header ? reader.load(rom, group, num) : std::nullopt;
        rom.clear_error();
        if (!grid) continue;
        auto [w, h] = grid->map_bounds();
        Json blocks = Json::array(), behaviors = Json::array();
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++) {
                blocks.push_back(grid->block(x + grid->offset, y + grid->offset));
                behaviors.push_back(grid->behavior_at(x + grid->offset, y + grid->offset));
            }
        Json border = Json::array();
        for (uint16_t b : grid->border)
            if (b != gen3::GridUndefined) border.push_back(b);
        out["maps"].push_back({{"group", group},
                               {"num", num},
                               {"name", name},
                               {"section", section_name(d, header->section)},
                               {"map_type", header->map_type},
                               {"layout_id", header->layout_id},
                               {"width", w},
                               {"height", h},
                               {"blocks", blocks},
                               {"behaviors", behaviors},
                               {"border", border},
                               {"primary", grid->primary_tileset},
                               {"secondary", grid->secondary_tileset}});
        std::string key = hex(grid->primary_tileset) + "," + hex(grid->secondary_tileset);
        if (!out["attributes"].contains(key)) {
            out["attributes"][key] = reader.attributes(rom, header->layout);
            rom.clear_error();
        }
    }
    std::cout << out.dump() << "\n";
    return 0;
}

int fill_ground_cmd() {
    std::stringstream in;
    in << std::cin.rdbuf();
    Json j = Json::parse(in.str(), nullptr, false);
    if (j.is_discarded() || !j.is_object()) return fail("fill-ground: stdin isn't a JSON object");
    int w = j.value("width", 0), h = j.value("height", 0);
    std::vector<GroundClass> classes;
    for (const auto& c : j.value("classes", Json::array())) {
        GroundClass g;
        g.name = c.value("name", "");
        g.fill_last = c.value("fill_last", false);
        classes.push_back(g);
    }
    std::vector<int> cells = j.value("cells", std::vector<int>{});
    if (w <= 0 || h <= 0 || cells.size() != static_cast<size_t>(w) * h)
        return fail("fill-ground: cells must be width x height");
    auto levels = j.value("levels", std::vector<int>{});
    if (!levels.empty() && levels.size() != cells.size()) return fail("fill-ground: levels must match cells");
    fill_ground(cells, w, h, classes, levels);
    std::cout << Json{{"cells", cells}}.dump() << "\n";
    return 0;
}

}  // namespace

int main(int argc, char** argv) {
    std::string cmd = argc > 1 ? argv[1] : "";
    if (cmd == "maps" && argc == 3) return maps(argv[2]);
    if (cmd == "objects" && argc == 3) return objects(argv[2]);
    if (cmd == "fill-ground" && argc == 2) return fill_ground_cmd();
    return fail("usage: gba3d-data maps ROM | gba3d-data objects ROM | gba3d-data fill-ground < cells.json");
}
