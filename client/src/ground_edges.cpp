#include "ground_edges.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <optional>
#include <utility>

namespace gba3d {

using emerald::GroundEdge;
using emerald::GroundLook;
using emerald::GroundOutline;

namespace {

constexpr int Pixels = GroundOutline::Size, Half = Pixels / 2;
constexpr int Step = Pixels / GroundEdges::Samples;   // pixels a texel
constexpr int Reach = 4;                              // pixels softened over, each way from a texel's middle
constexpr float Softness = 1.4f;                      // standard deviation, in pixels: enough to lose the steps
static_assert(Step == 2, "a texel's middle lies on a corner between pixels, as weights() has it");

/// How much a pixel counts, by its distance from the texel's middle along one axis.
std::array<float, 2 * Reach> weights() {
    std::array<float, 2 * Reach> w{};
    for (int i = 0; i < 2 * Reach; i++) {
        float d = i - Reach + 0.5f;
        w[static_cast<size_t>(i)] = std::exp(-d * d / (2 * Softness * Softness));
    }
    return w;
}

/// The line between two classes: which of them it runs along, and its number.
struct Line {
    int over = 0;
    uint8_t number = 0;
};

}  // namespace

std::vector<GroundEdge> ground_edge_looks(const std::vector<GroundLook>& looks) {
    std::vector<GroundEdge> out;
    for (const auto& look : looks)
        for (const auto& [other, edge] : look.edges)
            if (std::find(out.begin(), out.end(), edge) == out.end()) out.push_back(edge);
    return out;
}

std::vector<uint8_t> ground_palette(const std::vector<GroundLook>& looks,
                                    const std::function<emerald::Colour(int)>& colour, int& width) {
    const auto edges = ground_edge_looks(looks);
    width = static_cast<int>(std::max({looks.size(), edges.size(), size_t{1}}));
    std::vector<uint8_t> out(4 * 4 * static_cast<size_t>(width), 255);
    auto put = [&](size_t x, int row, emerald::Colour c) {
        uint8_t* t = &out[4 * (static_cast<size_t>(row) * width + x)];
        for (float v : {c.r, c.g, c.b}) *t++ = static_cast<uint8_t>(std::lround(255 * std::clamp(v, 0.f, 1.f)));
    };
    for (size_t i = 0; i < looks.size(); i++) {
        put(i, 0, colour(static_cast<int>(i)));
        out[4 * i + 3] = static_cast<uint8_t>(looks[i].pattern);
        put(i, 1, {looks[i].lawn, looks[i].sand, looks[i].litter});
        out[4 * (static_cast<size_t>(width) + i) + 3] = static_cast<uint8_t>(std::lround(255 * looks[i].stones));
    }
    // A factor over 1 (a rim lighter than its ground) is stored as a share of the largest, whose
    // inverse goes in alpha.
    auto put_factor = [&](size_t x, int row, emerald::Colour c) {
        const float most = std::max({c.r, c.g, c.b, 1.f});
        put(x, row, {c.r / most, c.g / most, c.b / most});
        out[4 * (static_cast<size_t>(row) * width + x) + 3] = static_cast<uint8_t>(std::lround(255 / most));
    };
    for (size_t i = 0; i < edges.size(); i++) put_factor(i, 2, edges[i].rim), put_factor(i, 3, edges[i].band);
    return out;
}

GroundEdges ground_edges(int width, int height, const std::vector<int>& quarters, const std::vector<float>& levels,
                         const std::function<const GroundOutline*(int, int)>& outline,
                         const std::vector<GroundLook>& looks) {
    GroundEdges out;
    out.width = width * GroundEdges::Samples, out.height = height * GroundEdges::Samples;
    out.texels.assign(4 * static_cast<size_t>(out.width) * out.height, 0);
    const int n = static_cast<int>(looks.size());
    const auto styles = ground_edge_looks(looks);
    std::vector<std::optional<Line>> lines(static_cast<size_t>(n) * n);
    for (int a = 0; a < n; a++)
        for (const auto& [b, edge] : looks[static_cast<size_t>(a)].edges) {
            auto number = std::find(styles.begin(), styles.end(), edge) - styles.begin();
            Line line{a, static_cast<uint8_t>(number + 1)};
            // where both have one against the other, the class listed first has it
            for (size_t i : {static_cast<size_t>(a) * n + b, static_cast<size_t>(b) * n + a})
                if (!lines[i]) lines[i] = line;
        }

    std::vector<const GroundOutline*> outlines(static_cast<size_t>(width) * height);
    for (int y = 0; y < height; y++)
        for (int x = 0; x < width; x++) outlines[static_cast<size_t>(y) * width + x] = outline(x, y);
    auto tile = [&](int x, int y) { return static_cast<size_t>(y) * width + x; };
    auto quarter = [&](int qx, int qy) { return quarters[static_cast<size_t>(qy) * 2 * width + qx]; };
    auto pixel = [&](int px, int py) {
        if (const auto* o = outlines[tile(px / Pixels, py / Pixels)])
            return static_cast<int>(o->classes[static_cast<size_t>(py % Pixels) * Pixels + px % Pixels]);
        return quarter(px / Half, py / Half);
    };

    // the classes in each quarter: only a quarter that has a line in it or beside it (the
    // terrain blends a quarter with the ones around it) needs its texels worked out
    std::vector<std::vector<int>> found(quarters.size());
    for (int qy = 0; qy < 2 * height; qy++)
        for (int qx = 0; qx < 2 * width; qx++) {
            auto& classes = found[static_cast<size_t>(qy) * 2 * width + qx];
            // the terrain's blend has the quarter's own class in it, whatever its outline shows
            if (int c = quarter(qx, qy); c >= 0) classes.push_back(c);
            if (!outlines[tile(qx / 2, qy / 2)]) continue;
            for (int y = 0; y < Half; y++)
                for (int x = 0; x < Half; x++)
                    if (int c = pixel(qx * Half + x, qy * Half + y);
                        std::find(classes.begin(), classes.end(), c) == classes.end())
                        classes.push_back(c);
        }
    std::vector<int> near;
    auto line_near = [&](int qx, int qy) {
        near.clear();
        const float level = levels[tile(qx / 2, qy / 2)];
        for (int y = std::max(0, qy - 1); y <= std::min(2 * height - 1, qy + 1); y++)
            for (int x = std::max(0, qx - 1); x <= std::min(2 * width - 1, qx + 1); x++) {
                if (levels[tile(x / 2, y / 2)] != level) continue;
                for (int c : found[static_cast<size_t>(y) * 2 * width + x])
                    if (std::find(near.begin(), near.end(), c) == near.end()) near.push_back(c);
            }
        for (int a : near)
            for (int b : near)
                if (lines[static_cast<size_t>(a) * n + b]) return true;
        return false;
    };

    const auto weight = weights();
    std::vector<std::pair<int, float>> shares;   // (class, how much of it)
    constexpr int PerQuarter = GroundEdges::Samples / 2;
    for (int qy = 0; qy < 2 * height; qy++)
        for (int qx = 0; qx < 2 * width; qx++) {
            if (quarter(qx, qy) < 0 || !line_near(qx, qy)) continue;
            const float level = levels[tile(qx / 2, qy / 2)];
            for (int ty = qy * PerQuarter; ty < (qy + 1) * PerQuarter; ty++)
                for (int tx = qx * PerQuarter; tx < (qx + 1) * PerQuarter; tx++) {
                    shares.clear();
                    for (int j = 0; j < 2 * Reach; j++)
                        for (int i = 0; i < 2 * Reach; i++) {
                            const int px = tx * Step + 1 - Reach + i, py = ty * Step + 1 - Reach + j;
                            if (px < 0 || py < 0 || px >= width * Pixels || py >= height * Pixels) continue;
                            if (levels[tile(px / Pixels, py / Pixels)] != level) continue;
                            const int c = pixel(px, py);
                            if (c < 0) continue;
                            const float w = weight[static_cast<size_t>(i)] * weight[static_cast<size_t>(j)];
                            auto it = std::find_if(shares.begin(), shares.end(), [&](auto& s) { return s.first == c; });
                            if (it == shares.end()) shares.push_back({c, w});
                            else it->second += w;
                        }
                    // the two classes there is most of
                    std::sort(shares.begin(), shares.end(), [](auto& a, auto& b) {
                        return a.second != b.second ? a.second > b.second : a.first < b.first;
                    });
                    auto [a, of_a] = shares[0];
                    auto [b, of_b] = shares.size() > 1 ? shares[1] : std::pair{a, 0.f};
                    uint8_t number = GroundEdges::Plain;
                    if (a != b) {
                        const auto& line = lines[static_cast<size_t>(a) * n + b];
                        if (line) number = line->number;
                        if (line ? line->over == b : b < a) std::swap(a, b), std::swap(of_a, of_b);
                    }
                    uint8_t* t = &out.texels[4 * (static_cast<size_t>(ty) * out.width + tx)];
                    t[0] = static_cast<uint8_t>(a), t[1] = static_cast<uint8_t>(b);
                    t[2] = static_cast<uint8_t>(std::lround(255 * of_a / (of_a + of_b)));
                    t[3] = number;
                }
        }
    return out;
}

}  // namespace gba3d
