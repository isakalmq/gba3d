// Reads heights_<game>.json (written by tools/heights) and ground_looks.json.
#include <algorithm>
#include <stdexcept>

#include "decode.hpp"
#include "heights.hpp"

namespace emerald {

using decode::Json;
using decode::optional;
using decode::required;

/// "#rrggbb", or [r, g, b] with 1 as full.
bool decode_value(const Json& j, Colour& out) {
    float rgb[3];
    if (j.is_string()) {
        const auto& hex = j.get_ref<const std::string&>();
        if (hex.size() != 7 || hex[0] != '#' || hex.find_first_not_of("0123456789abcdefABCDEF", 1) != std::string::npos)
            return false;
        for (size_t i = 0; i < 3; i++) rgb[i] = std::stoi(hex.substr(1 + 2 * i, 2), nullptr, 16) / 255.f;
    } else {
        if (!j.is_array() || j.size() != 3 || !std::ranges::all_of(j, &Json::is_number)) return false;
        for (size_t i = 0; i < 3; i++) rgb[i] = j[i].get<float>();
    }
    out = {rgb[0], rgb[1], rgb[2]};
    return true;
}

namespace {

/// What a file says that doesn't hold together.
void check(bool right, const std::string& where, const char* why) {
    if (!right) throw std::runtime_error(where + ": " + why);
}

using Rows = std::vector<std::string>;

enum class Side { Down, Up, Left, Right };   // as Dirs
constexpr auto names(Tag<Side>) { return std::array{"down", "up", "left", "right"}; }

struct StyleFile : TerrainStyle {
    struct Colours {
        Colour top, lip, face, crease;
    } colours;
};
constexpr auto fields(Tag<StyleFile::Colours>) {
    using C = StyleFile::Colours;
    return std::tuple{required("top", &C::top), required("lip", &C::lip), required("face", &C::face),
                      required("crease", &C::crease)};
}
constexpr auto fields(Tag<StyleFile>) {
    using S = StyleFile;
    return std::tuple{decode::Unread{"keep_blue"},   // tools/heights/styles.py's
                      required("name", &S::name),           required("shape", &S::shape),
                      optional("steepness", &S::steepness), optional("relief", &S::relief),
                      optional("detail", &S::detail),       optional("bands", &S::bands),
                      required("colors", &S::colours)};
}

struct ConnectionFile {
    Side direction{};
    int offset = 0, shift = 0;
    std::string map;
};
constexpr auto fields(Tag<ConnectionFile>) {
    using C = ConnectionFile;
    return std::tuple{required("direction", &C::direction), required("offset", &C::offset), required("map", &C::map),
                      optional("shift", &C::shift)};
}

struct MapFile {
    int width = 0, height = 0;
    Rows rows, style_rows, ground_rows, surface_rows, coastal_rows, rock_rows, rock_water_rows, ground_class_rows,
        outline_rows;
    std::vector<Colour> ground_colours;
    std::vector<size_t> outlines;
    std::vector<std::vector<float>> decks;   // x, y, height, the x and y of the tile under it, a ramp's rise
    std::vector<ConnectionFile> connections;
};
constexpr auto fields(Tag<MapFile>) {
    using M = MapFile;
    return std::tuple{required("width", &M::width),
                      required("height", &M::height),
                      required("rows", &M::rows),
                      required("style_rows", &M::style_rows),
                      required("ground_rows", &M::ground_rows),
                      required("ground_colors", &M::ground_colours),
                      optional("surface_rows", &M::surface_rows),
                      optional("coastal_rows", &M::coastal_rows),
                      optional("rock_rows", &M::rock_rows),
                      optional("rock_water_rows", &M::rock_water_rows),
                      optional("ground_class_rows", &M::ground_class_rows),
                      optional("outlines", &M::outlines),
                      optional("outline_rows", &M::outline_rows),
                      optional("decks", &M::decks),
                      required("connections", &M::connections)};
}

struct HeightsFile {
    std::string game_code;
    std::vector<StyleFile> styles;
    std::vector<GroundClass> ground_classes;
    std::vector<Rows> ground_outlines;
    std::map<std::string, MapFile> maps;
};
constexpr auto fields(Tag<HeightsFile>) {
    using H = HeightsFile;
    return std::tuple{required("game_code", &H::game_code),
                      required("styles", &H::styles),
                      optional("ground_classes", &H::ground_classes),
                      optional("ground_outlines", &H::ground_outlines),
                      required("maps", &H::maps),
                      decode::Unread{"units"},
                      decode::Unread{"generated_by"}};
}

/// A look with its edges as the file has them: by a class's name, its family's, or "*" for any.
struct LookFile : GroundLook {
    std::map<std::string, GroundEdge> against;

    /// The most exact entry for a class, or nullptr.
    const GroundEdge* edge(const std::string& other) const {
        for (const auto& name : {other, other.substr(0, other.find('.')), std::string("*")})
            if (const auto e = against.find(name); e != against.end()) return &e->second;
        return nullptr;
    }
};
constexpr auto fields(Tag<LookFile>) {
    using L = LookFile;
    return std::tuple{optional("pattern", &L::pattern), optional("stone", &L::stone),   optional("lawn", &L::lawn),
                      optional("sand", &L::sand),       optional("litter", &L::litter), optional("stones", &L::stones),
                      optional("colour", &L::colour),   optional("edges", &L::against)};
}
bool within(const Colour& c, float most) { return std::min({c.r, c.g, c.b}) >= 0 && std::max({c.r, c.g, c.b}) <= most; }
const char* invalid(const LookFile& l) {
    const auto [least, most] = std::minmax({l.lawn, l.sand, l.litter, l.stones});
    return least < 0 || most > 1 || !within(l.colour.value_or(Colour{}), 1) ? "is out of 0-1" : nullptr;
}

struct LooksFile {
    std::map<std::string, LookFile> looks;
};
constexpr auto fields(Tag<LooksFile>) {
    return std::tuple{required("looks", &LooksFile::looks), decode::Unread{"grass_growth"}};
}

/// Rows of digits (0-9, a-z, A-Z), one each tile, all below `end`; none at all if the map has none.
std::vector<uint8_t> tiles(const Rows& rows, int width, int height, size_t end, const std::string& where) {
    static constexpr std::string_view Digits = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ";
    std::vector<uint8_t> out;
    if (rows.empty()) return out;
    check(static_cast<int>(rows.size()) == height, where, "the wrong number of rows");
    for (const auto& row : rows) {
        check(static_cast<int>(row.size()) == width, where, "a row of the wrong width");
        for (char c : row) {
            const size_t digit = Digits.find(c);
            check(digit < end, where, "a tile's digit is out of range");
            out.push_back(static_cast<uint8_t>(digit));
        }
    }
    return out;
}
constexpr size_t AnyDigit = 62;

MapHeights map_heights(const std::string& name, const MapFile& f, const Heights& all) {
    MapHeights m;
    m.width = f.width, m.height = f.height;
    check(!f.rows.empty() && !f.style_rows.empty() && !f.ground_rows.empty(), name, "a map without tiles");
    auto read = [&](const Rows& rows, size_t end, int scale = 1) {
        return tiles(rows, scale * f.width, scale * f.height, end, name);
    };
    m.heights = read(f.rows, AnyDigit);
    m.styles = read(f.style_rows, all.styles.size());
    m.ground_colours = f.ground_colours;
    m.ground = read(f.ground_rows, f.ground_colours.size());
    m.surfaces = read(f.surface_rows, static_cast<size_t>(SurfaceRole::Unknown) + 1);
    m.coastal = read(f.coastal_rows, AnyDigit);
    m.rocks = read(f.rock_rows, (RockInSea | RockEdges) + 1);
    m.rock_water = read(f.rock_water_rows, AnyDigit);
    m.ground_classes = read(f.ground_class_rows, all.ground_classes.size(), 2);

    check(m.rocks.size() == m.rock_water.size(), name, "rock coverage and water levels must be supplied together");
    for (size_t i = 0; i < m.rocks.size(); ++i)
        check(!m.rocks[i] || (m.rocks[i] & RockInSea && m.rock_water[i] < m.heights[i]), name,
              "sea rock must rise above its water");
    for (size_t i : f.outlines) check(i < all.outlines.size(), name, "a ground outline is out of range");
    for (uint8_t t : read(f.outline_rows, f.outlines.size() + 1))
        m.outlines.push_back(t ? static_cast<uint16_t>(f.outlines[t - 1u] + 1) : uint16_t{0});
    for (const auto& d : f.decks) {
        check(d.size() == 5 || d.size() == 7, name, "a deck is 5 or 7 numbers");
        const auto x = static_cast<int>(d[0]), y = static_cast<int>(d[1]);
        const auto under_x = static_cast<int>(d[3]), under_y = static_cast<int>(d[4]);
        check(m.inside(x, y) && m.inside(under_x, under_y), name, "a bridge's deck outside the map");
        const bool ramp = d.size() == 7;
        m.decks[{x, y}] = {d[2], under_x, under_y, ramp ? d[5] : 0, ramp ? d[6] : 0};
    }
    for (const auto& c : f.connections)
        m.connections.push_back({Dirs[static_cast<size_t>(c.direction)], c.offset, c.map, c.shift});
    return m;
}

}  // namespace

constexpr auto names(Tag<TerrainStyle::Shape>) {
    return std::array{"creased", "strata", "rounded", "jagged", "smooth"};
}
constexpr auto names(Tag<GroundLook::Pattern>) {
    return std::array{"plain", "herringbone",   "cobbles",       "quay",    "fine_gravel", "diamond_setts", "turf",
                      "ash",   "loose_cobbles", "trodden_grass", "ripples", "dug_soil",    "dirt_path",     "bed_soil"};
}
constexpr auto fields(Tag<GroundClass>) {
    using G = GroundClass;
    return std::tuple{required("name", &G::name), required("color", &G::colour), optional("fill_last", &G::fill_last),
                      optional("unknown", &G::unknown)};
}
constexpr auto fields(Tag<GroundEdge>) {
    return std::tuple{optional("rim", &GroundEdge::rim), optional("band", &GroundEdge::band)};
}
const char* invalid(const GroundEdge& e) {
    return within(e.rim, 1.5f) && within(e.band, 1.5f) ? nullptr : "is out of 0-1.5";
}

Heights Heights::parse(std::string_view text) {
    auto file = decode::parse_or_throw<HeightsFile>(text, "heights");
    Heights out;
    out.game_code = file.game_code;
    out.ground_classes = std::move(file.ground_classes);
    for (const auto& s : file.styles) {
        TerrainStyle& style = out.styles.emplace_back(s);
        style.top = s.colours.top, style.lip = s.colours.lip;
        style.face = s.colours.face, style.crease = s.colours.crease;
    }
    for (const auto& rows : file.ground_outlines) {
        check(!rows.empty(), "outlines", "one without rows");
        std::ranges::copy(tiles(rows, GroundOutline::Size, GroundOutline::Size, out.ground_classes.size(), "outlines"),
                          out.outlines.emplace_back().classes.begin());
    }
    for (const auto& [name, map] : file.maps) out.maps.emplace(name, map_heights(name, map, out));
    return out;
}

std::vector<GroundLook> parse_ground_looks(std::string_view text, const std::vector<GroundClass>& classes) {
    const auto file = decode::parse_or_throw<LooksFile>(text, "ground looks");
    std::vector<GroundLook> out(classes.size());
    for (size_t i = 0; i < classes.size(); i++) {
        const auto it = file.looks.find(classes[i].name);
        if (it == file.looks.end()) continue;
        const LookFile& look = it->second;
        out[i] = look;
        out[i].crisp = look.against.contains("*") || look.against.contains("rock");
        for (size_t k = 0; k < classes.size(); k++)
            if (const GroundEdge* edge = look.edge(classes[k].name); edge && k != i)
                out[i].edges[static_cast<int>(k)] = *edge;
    }
    return out;
}

}  // namespace emerald
