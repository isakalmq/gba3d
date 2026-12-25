#include "floats.hpp"

#include <algorithm>
#include <cmath>
#include <tuple>

using namespace emerald;

namespace gba3d {

namespace {
constexpr float Tau = 6.28318531f;
constexpr float FrameSeconds = 1.f / 60.f;
/// A log's weight moves onto it over this much of a tile around its edge, as a step does.
constexpr float StepOn = 0.5f;
/// A log tilts back a little faster than it rises.
constexpr float TiltRate = 1.25f;
/// The swell: how high it lifts a log and tilts it (per tile), and how long it takes, in seconds.
constexpr float SwellHeight = 0.010f, SwellSlope = 0.014f, SwellPeriod = 3.4f;

/// No two logs are quite alike: this one's give and pace, about 1.
float character(size_t log) { return log % 2 == 0 ? 1.08f : 0.93f; }

/// How a log lies once it is settled under someone at `at`: how far down, and its slope.
std::pair<float, float> settled(const FloatingBody& b, size_t log, std::optional<std::pair<float, float>> at) {
    if (!at) return {0.f, 0.f};
    // a track's tile coordinates: the middle of tile x is x + 0.5
    const float dx = at->first + 0.5f - (static_cast<float>(b.x) + static_cast<float>(b.width) / 2);
    const float dy = at->second + 0.5f - (static_cast<float>(b.y) + static_cast<float>(b.height) / 2);
    auto on = [](float d, int size) {
        return std::clamp((static_cast<float>(size) / 2 + StepOn / 2 - std::abs(d)) / StepOn, 0.f, 1.f);
    };
    const float load = on(dx, b.width) * on(dy, b.height) * character(log);
    const float along = b.lies_east() ? dx : dy, half = static_cast<float>(std::max(b.width, b.height)) / 2;
    return {b.buoyancy.sink * load, -b.buoyancy.tilt * std::clamp(along / half, -1.f, 1.f) * load};
}
}  // namespace

std::vector<FloatingBody> floating_bodies(const MapGrid& grid, const Game& game, const std::string& map_name) {
    std::vector<FloatingBody> out;
    for (const auto& o : game.objects.find(grid, map_name))
        if (const ObjectType* t = game.objects.type(o.type); t && t->buoyancy && !o.fragment)
            out.push_back({o.x, o.y, o.width, o.height, t->stand_height, *t->buoyancy});
    return out;
}

bool same_but_floats(const MapGrid& a, const MapGrid& b, const Game& game) {
    if (a.width != b.width || a.height != b.height || a.offset != b.offset || a.data != b.data ||
        a.primary_tileset != b.primary_tileset || a.secondary_tileset != b.secondary_tileset || a.border != b.border ||
        a.blocks.size() != b.blocks.size() || a.behaviors != b.behaviors)
        return false;
    for (int y = 0; y < a.height; y++)
        for (int x = 0; x < a.width; x++) {
            const int differs = a.block(x, y) ^ b.block(x, y);
            if (differs == 0) continue;
            if (differs & ~gen3::GridMetatileMask) return false;   // or its collision or elevation did
            const std::string *was = game.objects.part(a, x, y), *is = game.objects.part(b, x, y);
            if (!was || !is || *was != *is) return false;
            if (const ObjectType* t = game.objects.type(*is); !t || !t->buoyancy) return false;
        }
    return true;
}

void Floats::place(const std::vector<FloatingBody>& bodies, std::optional<std::pair<float, float>> at) {
    std::vector<Floating> now;
    for (const auto& body : bodies) {
        auto was = std::find_if(floating_.begin(), floating_.end(), [&](const auto& f) { return f.body == body; });
        if (was != floating_.end()) {
            now.push_back(*was);
            continue;
        }
        Floating f{body, std::vector<Log>(body.buoyancy.logs.size())};
        for (size_t i = 0; i < f.logs.size(); i++) std::tie(f.logs[i].sunk, f.logs[i].slope) = settled(body, i, at);
        now.push_back(std::move(f));
    }
    floating_ = std::move(now);
}

void Floats::step(std::optional<std::pair<float, float>> at) {
    frames_++;
    for (auto& f : floating_)
        for (size_t i = 0; i < f.logs.size(); i++) {
            Log& log = f.logs[i];
            const auto [sunk, slope] = settled(f.body, i, at);
            const float rate = Tau * f.body.buoyancy.bob / character(i), damping = f.body.buoyancy.damping;
            auto spring = [](float& value, float& speed, float to, float w, float ratio) {
                speed += (w * w * (to - value) - 2 * ratio * w * speed) * FrameSeconds;
                value += speed * FrameSeconds;
            };
            spring(log.sunk, log.sunk_speed, sunk, rate, damping);
            spring(log.slope, log.slope_speed, slope, rate * TiltRate, damping);
        }
}

FloatPose Floats::pose(const Floating& f, size_t i, double frames) {
    const Log& log = f.logs[i];
    // the swell comes from the south west, so logs further that way are ahead
    const auto time = static_cast<float>(std::fmod(frames * FrameSeconds / SwellPeriod, 1.0)) * Tau;
    const float phase = time + 0.9f * static_cast<float>(f.body.y - f.body.x) + 0.7f * static_cast<float>(i);
    return {f.body.rest - log.sunk + SwellHeight * std::sin(phase), log.slope + SwellSlope * std::cos(phase)};
}

std::optional<FloatPose> Floats::pose(int x, int y, size_t log, float ahead) const {
    for (const auto& f : floating_)
        if (f.body.x == x && f.body.y == y && log < f.logs.size()) {
            Floating later{f.body, f.logs};
            later.logs[log].sunk += f.logs[log].sunk_speed * FrameSeconds * ahead;
            later.logs[log].slope += f.logs[log].slope_speed * FrameSeconds * ahead;
            return pose(later, log, static_cast<double>(frames_) + ahead);
        }
    return std::nullopt;
}

std::optional<float> Floats::top(int x, int y, float ahead) const {
    for (const auto& f : floating_) {
        if (!f.body.covers(x, y) || f.logs.empty()) continue;
        const float along = f.body.lies_east()
                                ? static_cast<float>(x - f.body.x) + 0.5f - static_cast<float>(f.body.width) / 2
                                : static_cast<float>(y - f.body.y) + 0.5f - static_cast<float>(f.body.height) / 2;
        float sum = 0;   // a foot on each
        for (size_t i = 0; i < f.logs.size(); i++) {
            const FloatPose p = *pose(f.body.x, f.body.y, i, ahead);
            sum += p.height + p.slope * along;
        }
        return sum / static_cast<float>(f.logs.size());
    }
    return std::nullopt;
}

}  // namespace gba3d
