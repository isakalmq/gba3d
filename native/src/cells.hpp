// The cells of a grid, row by row: which are in it, where each is in a list, and loops over them.
#pragma once

#include <algorithm>
#include <cstddef>

namespace emerald {

struct Cells {
    int width = 0, height = 0;

    size_t count() const { return static_cast<size_t>(width) * height; }
    bool has(int x, int y) const { return x >= 0 && y >= 0 && x < width && y < height; }
    size_t at(int x, int y) const { return static_cast<size_t>(y) * width + x; }

    /// f(x, y) for every cell.
    template <class F>
    void each(F f) const {
        for (int y = 0; y < height; ++y)
            for (int x = 0; x < width; ++x) f(x, y);
    }
    /// f(x, y) for the cells there are from (x0, y0) to (x1, y1), both included.
    template <class F>
    void each_in(int x0, int y0, int x1, int y1, F f) const {
        for (int y = std::max(0, y0); y <= std::min(height - 1, y1); ++y)
            for (int x = std::max(0, x0); x <= std::min(width - 1, x1); ++x) f(x, y);
    }
    /// f(x, y) for the cells at most `reach` from (x, y) each way, it included.
    template <class F>
    void each_near(int x, int y, int reach, F f) const {
        each_in(x - reach, y - reach, x + reach, y + reach, f);
    }
};

}  // namespace emerald
