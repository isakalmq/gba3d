#include "bursts.hpp"

#include <cmath>

namespace gba3d {

void Bursts::update(const std::vector<emerald::FieldEffect>& effects, uint32_t frame) {
    std::erase_if(bursts_, [&](const Burst& b) { return frame - b.start > Life; });
    std::map<int, emerald::FieldEffect> now;
    for (const emerald::FieldEffect& e : effects) {
        now[e.sprite] = e;
        const auto was = last_.find(e.sprite);
        // another effect may take over a sprite from one frame to the next: nobody gets that far in a frame
        const bool same = was != last_.end() && was->second.kind == e.kind && std::abs(was->second.x - e.x) < 0.9f &&
                          std::abs(was->second.y - e.y) < 0.9f;
        // one that was there before the view was (a map that loads, a loaded state) is past its start
        if (same ? was->second.step != e.step : e.step == 0)
            bursts_.push_back({e.kind, e.step, e.x, e.y, frame, ++count_ * 2654435761u});
    }
    last_ = std::move(now);
}

void Bursts::shift(const emerald::MapShift& by) {
    const auto dx = static_cast<float>(by.dx), dy = static_cast<float>(by.dy);
    for (Burst& b : bursts_) b.x += dx, b.y += dy;
    for (auto& [_, e] : last_) e.x += dx, e.y += dy;
}

void Bursts::clear() {
    bursts_.clear();
    last_.clear();
}

}  // namespace gba3d
