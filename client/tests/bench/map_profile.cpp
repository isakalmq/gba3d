// Release benchmark over a paused Emerald checkpoint. See docs/map-performance.md.
#include <algorithm>
#include <array>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <memory>
#include <vector>

#include "game.hpp"
#include "gbahost.h"
#include "world_plan.hpp"

using namespace emerald;

namespace profile {
extern size_t calls, bytes;
}

namespace {

template <class F>
void measure(const char* label, int times, F run) {
    std::array<double, 11> samples{};
    run(); // Warm caches and scratch buffers before measuring.
    const size_t calls = profile::calls, bytes = profile::bytes;
    for (double& sample : samples) {
        const auto start = std::chrono::steady_clock::now();
        for (int j = 0; j < times; ++j) run();
        const auto elapsed = std::chrono::steady_clock::now() - start;
        sample = std::chrono::duration<double, std::micro>(elapsed).count() / times;
    }
    const size_t runs = times * samples.size();
    std::sort(samples.begin(), samples.end());
    std::printf("%-22s %10.3f us  %8zu alloc %10zu B\n", label, samples[samples.size() / 2],
                (profile::calls - calls) / runs, (profile::bytes - bytes) / runs);
}

uint64_t checksum(const gba3d::WorldPlan& plan) {
    uint64_t hash = 0;
    for (auto* v : {&plan.ground_rgba, &plan.ground_coverage, &plan.ground_palette, &plan.shore_rgba,
                    &plan.shore_coverage, &plan.ground_edges.texels, &plan.shore_edges.texels, &plan.shore})
        for (auto c : *v) hash = hash * 31 + c;
    return hash;
}

int fail(const char* message) {
    std::fprintf(stderr, "%s\n", message);
    return 1;
}

} // namespace

int main(int argc, char** argv) {
    if (argc != 3) return fail("Usage: map_profile emerald.gba RunningShoes.ss1");
    std::unique_ptr<gh, decltype(&gh_close)> h(gh_open(argv[1], nullptr), gh_close);
    const auto* game = Game::find("BPEE");
    if (!h || !game) return fail("Could not open Emerald");
    std::vector<uint8_t> state(gh_state_size(h.get()));
    if (!std::ifstream(argv[2], std::ios::binary).read(reinterpret_cast<char*>(state.data()), state.size()) ||
        !gh_load_state(h.get(), state.data()))
        return fail("Could not load checkpoint");
    MgbaCore core(h.get());
    GridReader reader(game->data);
    if (!reader.read_if_changed(core)) return fail("Checkpoint has no readable map");
    measure("unchanged", 50000, [&] {
        if (reader.read_if_changed(core) || !core.error().empty()) std::abort();
    });
    measure("forced refresh", 500, [&] {
        reader.forget();
        if (!reader.read_if_changed(core)) std::abort();
    });
    int maps = 0;
    for (const auto& [id, name] : game->data.maps) {
        if (name != "LITTLEROOT_TOWN" && name != "SLATEPORT_CITY" && name != "ROUTE119") continue;
        auto map = reader.load(core, id.first, id.second);
        if (!map || !core.error().empty()) return fail("Map read failed");
        auto fresh = [&] { return gba3d::plan_world(*map, *game, name); };
        const auto plan = fresh();
        auto repeat = [&] { return gba3d::plan_world(*map, *game, name, {}, &plan); };
        const auto hash = checksum(plan);
        if (checksum(repeat()) != hash) return fail("Reused textures differ from fresh textures");
        std::printf("%s %dx%d %llx\n", name.c_str(), map->width, map->height, static_cast<unsigned long long>(hash));
        measure("fresh", 1, fresh);
        measure("repeat", 2, repeat);
        if (plan.terrain_mesh) measure("mesh only", 1, [&] { return build_terrain(plan.terrain_input); });
        ++maps;
    }
    return maps == 3 ? 0 : fail("Missing benchmark map");
}
