#include "ground_edges.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <optional>
#include <utility>

#include "cells.hpp"

namespace gba3d {

using emerald::Cells;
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

namespace {

/// Draws the lines between the grounds of `tiles` tiles.
class Edges {
    static constexpr int PerQuarter = GroundEdges::Samples / 2;
    static constexpr int Span = (PerQuarter - 1) * Step + 2 * Reach;

    const Cells tiles_, quarters_{2 * tiles_.width, 2 * tiles_.height},
        pixels_{Pixels * tiles_.width, Pixels* tiles_.height};
    const std::vector<int>& classes_;
    const std::vector<float>& levels_;
    const size_t count_;   // of classes
    std::vector<std::optional<Line>> lines_;   // by the two classes
    std::vector<const GroundOutline*> outlines_;
    // The classes in each quarter, one quarter after another, as most have just one.
    std::vector<int> found_;
    std::vector<size_t> offsets_;
    std::array<int, Span * Span> window_{};
    const std::array<float, 2 * Reach> weight_ = weights();
    std::vector<float> totals_;
    std::vector<int> near_, touched_;

    std::optional<Line>& line(int a, int b) { return lines_[static_cast<size_t>(a) * count_ + b]; }

    void number_lines(const std::vector<GroundLook>& looks) {
        const auto styles = ground_edge_looks(looks);
        for (int a = 0; a < static_cast<int>(looks.size()); a++)
            for (const auto& [b, edge] : looks[static_cast<size_t>(a)].edges) {
                const auto number = std::find(styles.begin(), styles.end(), edge) - styles.begin();
                const Line own{a, static_cast<uint8_t>(number + 1)};
                // where both have one against the other, the class listed first has it
                for (auto* l : {&line(a, b), &line(b, a)})
                    if (!*l) *l = own;
            }
    }

    int pixel(int x, int y) const {
        if (const auto* o = outlines_[tiles_.at(x / Pixels, y / Pixels)])
            return static_cast<int>(o->classes[static_cast<size_t>(y % Pixels) * Pixels + x % Pixels]);
        return classes_[quarters_.at(x / Half, y / Half)];
    }

    void find_classes(int qx, int qy) {
        const size_t start = found_.size();
        offsets_.push_back(start);
        // the terrain's blend has the quarter's own class in it, whatever its outline shows
        if (const int c = classes_[quarters_.at(qx, qy)]; c >= 0) found_.push_back(c);
        if (!outlines_[tiles_.at(qx / 2, qy / 2)]) return;
        pixels_.each_in(qx * Half, qy * Half, qx * Half + Half - 1, qy * Half + Half - 1, [&](int x, int y) {
            const int c = pixel(x, y);
            if (std::find(found_.begin() + static_cast<std::ptrdiff_t>(start), found_.end(), c) == found_.end())
                found_.push_back(c);
        });
    }

    /// Only quarters near a line need filtering.
    bool line_near(int qx, int qy) {
        near_.clear();
        const float level = levels_[tiles_.at(qx / 2, qy / 2)];
        quarters_.each_near(qx, qy, 1, [&](int x, int y) {
            if (levels_[tiles_.at(x / 2, y / 2)] != level) return;
            const size_t q = quarters_.at(x, y);
            for (size_t i = offsets_[q]; i < offsets_[q + 1]; ++i)
                if (std::find(near_.begin(), near_.end(), found_[i]) == near_.end()) near_.push_back(found_[i]);
        });
        return std::any_of(near_.begin(), near_.end(), [&](int a) {
            return std::any_of(near_.begin(), near_.end(), [&](int b) { return line(a, b).has_value(); });
        });
    }

    /// The 16 overlapping filters in this quarter sample only 14 x 14 distinct pixels.
    /// Resolve outlines, bounds and height once per pixel, keeping the filter order intact.
    void fill_window(int qx, int qy) {
        const float level = levels_[tiles_.at(qx / 2, qy / 2)];
        for (int y = 0; y < Span; ++y)
            for (int x = 0; x < Span; ++x) {
                const int px = qx * Half + 1 - Reach + x, py = qy * Half + 1 - Reach + y;
                const bool valid = pixels_.has(px, py) && levels_[tiles_.at(px / Pixels, py / Pixels)] == level;
                window_[static_cast<size_t>(y * Span + x)] = valid ? pixel(px, py) : -1;
            }
    }

    float& total(int c) { return totals_[static_cast<size_t>(c)]; }

    /// Adds up the classes around texel (x, y) of the quarter, and lists them, the largest share first.
    void weigh(int x, int y) {
        touched_.clear();
        for (int j = 0; j < 2 * Reach; j++)
            for (int i = 0; i < 2 * Reach; i++) {
                const int c = window_[static_cast<size_t>((y * Step + j) * Span + x * Step + i)];
                if (c < 0) continue;
                if (total(c) == 0) touched_.push_back(c);
                total(c) += weight_[static_cast<size_t>(i)] * weight_[static_cast<size_t>(j)];
            }
        // Break ties by class number.
        std::sort(touched_.begin(), touched_.end(),
                  [&](int a, int b) { return total(a) != total(b) ? total(a) > total(b) : a < b; });
    }

    /// The texel's two largest classes, the one with the line along it first.
    void put(uint8_t* texel) {
        int a = touched_.front(), b = touched_.size() > 1 ? touched_[1] : a;
        float of_a = total(a), of_b = b == a ? 0.f : total(b);
        for (const int c : touched_) total(c) = 0;
        uint8_t number = GroundEdges::Plain;
        if (a != b) {
            const auto& between = line(a, b);
            if (between) number = between->number;
            if (between ? between->over == b : b < a) std::swap(a, b), std::swap(of_a, of_b);
        }
        texel[0] = static_cast<uint8_t>(a), texel[1] = static_cast<uint8_t>(b);
        texel[2] = static_cast<uint8_t>(std::lround(255 * of_a / (of_a + of_b)));
        texel[3] = number;
    }

public:
    Edges(Cells tiles, const std::vector<int>& quarters, const std::vector<float>& levels,
          const std::function<const GroundOutline*(int, int)>& outline, const std::vector<GroundLook>& looks)
        : tiles_(tiles),
          classes_(quarters),
          levels_(levels),
          count_(looks.size()),
          lines_(count_ * count_),
          totals_(count_) {
        number_lines(looks);
        outlines_.reserve(tiles_.count());
        tiles_.each([&](int x, int y) { outlines_.push_back(outline(x, y)); });
        found_.reserve(quarters.size());
        offsets_.reserve(quarters.size() + 1);
        quarters_.each([&](int x, int y) { find_classes(x, y); });
        offsets_.push_back(found_.size());
    }

    GroundEdges draw() {
        GroundEdges out;
        const Cells texels{tiles_.width * GroundEdges::Samples, tiles_.height * GroundEdges::Samples};
        out.width = texels.width, out.height = texels.height;
        out.texels.assign(4 * texels.count(), 0);
        quarters_.each([&](int qx, int qy) {
            if (classes_[quarters_.at(qx, qy)] < 0 || !line_near(qx, qy)) return;
            fill_window(qx, qy);
            for (int y = 0; y < PerQuarter; ++y)
                for (int x = 0; x < PerQuarter; ++x) {
                    weigh(x, y);
                    put(&out.texels[4 * texels.at(qx * PerQuarter + x, qy * PerQuarter + y)]);
                }
        });
        return out;
    }
};

}  // namespace

GroundEdges ground_edges(int width, int height, const std::vector<int>& quarters, const std::vector<float>& levels,
                         const std::function<const GroundOutline*(int, int)>& outline,
                         const std::vector<GroundLook>& looks) {
    return Edges({width, height}, quarters, levels, outline, looks).draw();
}

}  // namespace gba3d
