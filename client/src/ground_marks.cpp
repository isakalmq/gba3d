#include "ground_marks.hpp"

#include <algorithm>
#include <cmath>

namespace gba3d {

namespace {

int edge_bit(emerald::Dir d) {
    switch (d) {
        case emerald::Dir::North: return EdgeNorth;
        case emerald::Dir::South: return EdgeSouth;
        case emerald::Dir::West: return EdgeWest;
        case emerald::Dir::East: return EdgeEast;
        default: return 0;
    }
}

}  // namespace

MarkDraw mark_draw(const emerald::GroundMark& m, float since) {
    MarkDraw d;
    d.kind = m.kind;
    d.at = {m.x, m.y};
    float age = static_cast<float>(m.age) + std::clamp(since, 0.f, 1.f);
    float life = static_cast<float>(std::max(m.life, 1));
    d.progress = std::clamp(age / life, 0.f, 1.f);
    if (m.kind == emerald::MarkKind::Ripple) {
        d.at.y = std::round(m.y);
        d.opacity = 1 - d.progress * d.progress;
        return d;
    }
    float fade = static_cast<float>(std::clamp(m.fade_from, 0, m.life));
    d.opacity = age <= fade ? 1.f : std::clamp(1 - (age - fade) / std::max(life - fade, 1.f), 0.f, 1.f);
    if (m.kind == emerald::MarkKind::TireTracks) d.shape = edge_bit(m.edge_a) | edge_bit(m.edge_b);
    else d.shape = static_cast<int>(m.dir);
    return d;
}

}  // namespace gba3d
