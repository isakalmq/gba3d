// The C API over the C++ bridge. Every entry point catches what the C++ code throws and
// turns it into a NULL/0 result and a br_last_error() message.
#include "gba3d.h"

#include <cstdlib>
#include <cstring>
#include <exception>
#include <memory>
#include <string>
#include <string_view>

#include "controller.hpp"
#include "data.hpp"
#include "events.hpp"
#include "gba_video.hpp"
#include "host.hpp"
#include "ledges.hpp"
#include "map_features.hpp"
#include "map_grid.hpp"
#include "memory.hpp"
#include "snapshot.hpp"
#include "text.hpp"
#include "nlohmann/json.hpp"

using namespace emerald;

struct br_data {
    Data data;
};

struct br_memory {
    std::unique_ptr<Core> core;
};

struct br_grid {
    MapGrid grid;
};

struct br_grid_reader {
    GridReader reader;
};

struct br_field_reference {
    std::shared_ptr<const FieldReference> ref;
    std::vector<int32_t> tiles;   // ref->obj_tiles, in order

    explicit br_field_reference(FieldReference r)
        : ref(std::make_shared<const FieldReference>(std::move(r))), tiles(ref->obj_tiles.begin(), ref->obj_tiles.end()) {}
};

struct br_snapshot {
    std::shared_ptr<const Snapshot> snapshot;
};

struct br_host {
    Host host;
};

namespace {

thread_local std::string last_error;

void fail(const char* what) { last_error = what ? what : "unknown error"; }

/// Run f, returning its result, or `failed` and setting the error if it throws.
template <class R, class F>
R guard(R failed, F&& f) {
    try {
        last_error.clear();
        return f();
    } catch (const std::exception& e) {
        fail(e.what());
    } catch (...) {
        fail("unknown error");
    }
    return failed;
}

br_feature* feature_array(const std::vector<MapFeature>& fs, size_t* count) {
    auto* out = static_cast<br_feature*>(std::malloc(sizeof(br_feature) * (fs.empty() ? 1 : fs.size())));
    if (!out) throw std::bad_alloc();
    for (size_t i = 0; i < fs.size(); i++)
        out[i] = {static_cast<int32_t>(fs[i].kind), fs[i].x, fs[i].y, fs[i].mirrored ? 1 : 0,
                  static_cast<int32_t>(fs[i].facing), static_cast<int32_t>(fs[i].ledge)};
    *count = fs.size();
    return out;
}

br_fade to_c(const ScreenFade& f) { return {f.amount, f.r, f.g, f.b, 0}; }

char* dup(const std::string& s) {
    auto* p = static_cast<char*>(std::malloc(s.size() + 1));
    if (!p) throw std::bad_alloc();
    std::memcpy(p, s.c_str(), s.size() + 1);
    return p;
}

}  // namespace

extern "C" {

const char* br_last_error(void) { return last_error.c_str(); }

void br_free(void* p) { std::free(p); }

br_data* br_data_new(const char* json, size_t len) {
    return guard<br_data*>(nullptr, [&] {
        return new br_data{emerald::Data::parse(std::string_view(json, len))};
    });
}

void br_data_free(br_data* d) { delete d; }

char* br_text_decode(const br_data* d, const uint8_t* bytes, size_t len, int64_t stop) {
    return guard<char*>(nullptr, [&] {
        size_t s = stop < 0 ? SIZE_MAX : static_cast<size_t>(stop);
        return dup(decode_text(bytes, len, d->data.charmap, s));
    });
}

// -- memory ---------------------------------------------------------------------------------

br_memory* br_memory_mgba(struct gh* h) {
    return guard<br_memory*>(nullptr, [&] { return new br_memory{std::make_unique<MgbaCore>(h)}; });
}

br_memory* br_memory_callbacks(const br_core_callbacks* cb) {
    return guard<br_memory*>(nullptr, [&] {
        CoreCallbacks c{cb->ctx, cb->read, cb->set_keys, cb->run_frame, cb->frame};
        return new br_memory{std::make_unique<CallbackCore>(c)};
    });
}

void br_memory_free(br_memory* m) { delete m; }

// -- map grid -------------------------------------------------------------------------------

br_grid* br_grid_new(const br_data* d, const uint16_t* blocks, const uint8_t* behaviors, int width, int height,
                     int connections, uint32_t primary_tileset, const uint16_t* border) {
    return guard<br_grid*>(nullptr, [&] {
        if (width < 0 || height < 0) throw std::invalid_argument("negative grid size");
        size_t n = static_cast<size_t>(width) * height;
        auto* g = new br_grid{};
        g->grid.data = &d->data;
        g->grid.blocks.assign(blocks, blocks + n);
        g->grid.behaviors.assign(behaviors, behaviors + n);
        g->grid.width = width;
        g->grid.height = height;
        g->grid.connections = connections;
        g->grid.primary_tileset = primary_tileset;
        if (border) std::copy(border, border + 4, g->grid.border.begin());
        return g;
    });
}

void br_grid_free(br_grid* g) { delete g; }

void br_grid_info(const br_grid* g, int* width, int* height, int* connections, uint32_t* primary_tileset,
                  uint16_t* border4) {
    *width = g->grid.width;
    *height = g->grid.height;
    *connections = g->grid.connections;
    *primary_tileset = g->grid.primary_tileset;
    std::copy(g->grid.border.begin(), g->grid.border.end(), border4);
}

const uint16_t* br_grid_blocks(const br_grid* g) { return g->grid.blocks.data(); }
const uint8_t* br_grid_behaviors(const br_grid* g) { return g->grid.behaviors.data(); }
int br_grid_collision(const br_grid* g, int bx, int by) { return g->grid.collision(bx, by); }
int br_grid_elevation(const br_grid* g, int bx, int by) { return g->grid.elevation(bx, by); }
int br_grid_behavior(const br_grid* g, int bx, int by) { return g->grid.behavior_at(bx, by); }
int br_grid_metatile(const br_grid* g, int bx, int by) { return g->grid.metatile(bx, by); }
int br_grid_drawn_metatile(const br_grid* g, int bx, int by) { return g->grid.drawn_metatile(bx, by); }
int br_grid_defined(const br_grid* g, int bx, int by) { return g->grid.defined(bx, by) ? 1 : 0; }

br_grid_reader* br_grid_reader_new(const br_data* d) {
    return guard<br_grid_reader*>(nullptr, [&] { return new br_grid_reader{GridReader(d->data)}; });
}

void br_grid_reader_free(br_grid_reader* r) { delete r; }

br_grid* br_grid_read(br_grid_reader* r, br_memory* m) {
    return guard<br_grid*>(nullptr, [&]() -> br_grid* {
        auto g = r->reader.read(*m->core);
        return g ? new br_grid{std::move(*g)} : nullptr;
    });
}

// -- map features ---------------------------------------------------------------------------

br_feature* br_features_find(const br_grid* g, int margin, size_t* count) {
    return guard<br_feature*>(nullptr, [&] { return feature_array(features::find(g->grid, margin), count); });
}

br_feature* br_ledges_find(const br_grid* g, size_t* count) {
    return guard<br_feature*>(nullptr, [&] { return feature_array(ledges::find(g->grid), count); });
}

int br_feature_is_tree_tile(const br_grid* g, int x, int y) { return features::is_tree_tile(g->grid, x, y); }
int br_feature_is_flower_tile(const br_grid* g, int x, int y) { return features::is_flower_tile(g->grid, x, y); }
int br_feature_is_sign_tile(const br_grid* g, int x, int y) { return features::is_sign_tile(g->grid, x, y); }
int br_feature_is_plain_grass(const br_grid* g, int x, int y) { return features::is_plain_grass(g->grid, x, y); }
int br_feature_is_grass(const br_data* d, int behavior) { return features::is_grass(d->data, behavior); }
int br_feature_is_building(int kind) { return features::is_building(static_cast<FeatureKind>(kind)); }

void br_feature_block_size(int kind, int* width, int* height) {
    auto [w, h] = features::block_size(static_cast<FeatureKind>(kind));
    *width = w;
    *height = h;
}

size_t br_building_count(void) { return features::buildings().size(); }

int br_building(size_t i, int* kind, int* width, int* height, int* mirrored, const int** cells) {
    auto bs = features::buildings();
    if (i >= bs.size()) return 0;
    *kind = static_cast<int>(bs[i].kind);
    *width = bs[i].width;
    *height = bs[i].height;
    *mirrored = bs[i].mirrored;
    *cells = bs[i].cells.data();
    return 1;
}

int br_ledge_ccw(int dir) { return static_cast<int>(ledges::ccw(static_cast<Dir>(dir))); }

size_t br_ledge_ports(int shape, int facing, int* out) {
    auto ps = ledges::ports(static_cast<LedgeShape>(shape), static_cast<Dir>(facing));
    for (size_t i = 0; i < ps.size() && i < 2; i++) {
        out[2 * i] = static_cast<int>(ps[i].port);
        out[2 * i + 1] = static_cast<int>(ps[i].drop);
    }
    return ps.size();
}

}  // extern "C"

// -- GBA video ------------------------------------------------------------------------------

extern "C" {

int br_scanlines_read(br_memory* m, const br_hblank_write* writes, size_t n, uint16_t* out) {
    return guard<int>(0, [&] {
        std::vector<HBlankWrite> w(n);
        for (size_t i = 0; i < n; i++) w[i] = {writes[i].line, writes[i].reg, writes[i].value};
        auto regs = ScanlineRegisters::read(*m->core, w);
        for (int y = 0; y < gba::Height; y++) std::copy(regs.lines[y].begin(), regs.lines[y].end(), out + y * gba::VideoRegs);
        return 1;
    });
}

br_field_reference* br_field_reference_capture(br_memory* m, int field_palettes) {
    return guard<br_field_reference*>(nullptr, [&] {
        return new br_field_reference(FieldReference::capture(*m->core, field_palettes));
    });
}

br_field_reference* br_field_reference_new(const uint16_t* scroll8, const uint16_t* palette, size_t palette_len,
                                           const int32_t* obj_tiles, size_t obj_tiles_len) {
    return guard<br_field_reference*>(nullptr, [&] {
        FieldReference r;
        std::copy(scroll8, scroll8 + 8, r.scroll.begin());
        r.palette.assign(palette, palette + palette_len);
        r.obj_tiles.insert(obj_tiles, obj_tiles + obj_tiles_len);
        return new br_field_reference(std::move(r));
    });
}

void br_field_reference_free(br_field_reference* r) { delete r; }

void br_field_reference_get(const br_field_reference* r, uint16_t* scroll8, const uint16_t** palette,
                            size_t* palette_len, const int32_t** obj_tiles, size_t* obj_tiles_len) {
    std::copy(r->ref->scroll.begin(), r->ref->scroll.end(), scroll8);
    *palette = r->ref->palette.data();
    *palette_len = r->ref->palette.size();
    *obj_tiles = r->tiles.data();
    *obj_tiles_len = r->tiles.size();
}

int br_compose(br_memory* m, const uint16_t* scanlines, const br_field_reference* r, int field_bgs, int field_palettes,
               float* field, uint8_t* overlay, br_fade* fade) {
    return guard<int>(0, [&] {
        ScanlineRegisters regs;
        for (int y = 0; y < gba::Height; y++)
            std::copy(scanlines + y * gba::VideoRegs, scanlines + (y + 1) * gba::VideoRegs, regs.lines[y].begin());
        auto c = compose(*m->core, regs, *r->ref, field_bgs, field_palettes);
        std::copy(c.field.begin(), c.field.end(), field);
        std::copy(c.overlay.begin(), c.overlay.end(), overlay);
        *fade = to_c(c.field_fade);
        return 1;
    });
}

// -- snapshots ------------------------------------------------------------------------------

br_snapshot* br_snapshot_read(const br_data* d, br_memory* m, uint32_t frame, const br_snapshot* prev) {
    return guard<br_snapshot*>(nullptr, [&] {
        return new br_snapshot{std::make_shared<const Snapshot>(
            read_snapshot(*m->core, d->data, frame, prev ? prev->snapshot.get() : nullptr))};
    });
}

void br_snapshot_free(br_snapshot* s) { delete s; }

char* br_snapshot_json(const br_snapshot* s) {
    return guard<char*>(nullptr, [&] { return dup(snapshot_json(*s->snapshot)); });
}

int br_snapshot_composite(const br_snapshot* s, const float** field, const uint8_t** overlay, br_fade* fade) {
    auto& c = s->snapshot->field_composite;
    if (!c) return 0;
    *field = c->field.data();
    *overlay = c->overlay.data();
    *fade = to_c(c->field_fade);
    return 1;
}

int br_frame_finished(const br_data* d, br_memory* m) {
    return guard<int>(-1, [&] { return frame_finished(*m->core, d->data) ? 1 : 0; });
}

int br_dialogue_frame_shown(const br_data* d, br_memory* m) {
    return guard<int>(-1, [&] { return dialogue_frame_shown(*m->core, d->data) ? 1 : 0; });
}

char* br_text_box(const char* shown, int waiting, int lines) {
    return guard<char*>(nullptr, [&] { return dup(TextInfo::text_box(shown, waiting != 0, lines)); });
}

void br_field_fade(const uint16_t* palette, size_t len, const br_field_reference* r, int field_palettes, br_fade* out) {
    *out = to_c(field_fade(palette, len, *r->ref, field_palettes));
}

}  // extern "C"

// -- the host loop --------------------------------------------------------------------------

namespace {
nlohmann::json updates_json(std::vector<IntentUpdate> updates) {
    auto out = nlohmann::json::array();
    for (auto& u : updates) out.push_back({u.id, static_cast<int>(u.status), u.reason});
    return out;
}
}  // namespace

extern "C" {

br_host* br_host_new(const br_data* d, br_memory* core, int check_rom) {
    return guard<br_host*>(nullptr, [&] { return new br_host{Host(*core->core, d->data, check_rom != 0)}; });
}

void br_host_free(br_host* h) { delete h; }

int br_host_submit(br_host* h, int32_t id, const br_intent_args* a, int replace) {
    return guard<int>(0, [&] {
        Intent it;
        it.id = id;
        it.kind = static_cast<IntentKind>(a->kind);
        it.x = a->x;
        it.y = a->y;
        if (a->has_local_id) it.local_id = a->local_id;
        it.direction = static_cast<Dir>(a->direction);
        it.until_closed = a->until_closed != 0;
        it.index = a->index;
        it.buttons = a->buttons;
        it.frames = a->frames;
        h->host.submit(std::move(it), replace != 0);
        return 1;
    });
}

void br_host_cancel(br_host* h, const char* reason) { h->host.cancel(reason ? reason : "cancelled"); }

int br_host_busy(const br_host* h) { return const_cast<br_host*>(h)->host.controller().busy(); }

int br_host_current(const br_host* h, int32_t* id) {
    auto* c = const_cast<br_host*>(h)->host.controller().current();
    if (!c) return 0;
    *id = c->id;
    return 1;
}

void br_host_set_raw_keys(br_host* h, uint32_t keys) { h->host.raw_keys = keys; }
uint32_t br_host_raw_keys(const br_host* h) { return h->host.raw_keys; }

char* br_host_step(br_host* h, int has_raw, uint32_t raw) {
    return guard<char*>(nullptr, [&] {
        auto r = h->host.step(has_raw ? std::optional<uint32_t>(raw) : std::nullopt);
        nlohmann::json j;
        j["held"] = r.held;
        j["keys"] = r.keys;
        j["events"] = nlohmann::json::parse(events_json(r.events));
        auto finished = nlohmann::json::array();
        for (auto& f : r.finished) finished.push_back(f->id);
        j["finished"] = finished;
        j["current"] = r.current ? nlohmann::json(r.current->id) : nlohmann::json(nullptr);
        j["gridVersion"] = h->host.grid_version();
        j["updates"] = updates_json(h->host.controller().take_updates());
        return dup(j.dump());
    });
}

char* br_host_take_updates(br_host* h) {
    return guard<char*>(nullptr, [&] { return dup(updates_json(h->host.controller().take_updates()).dump()); });
}

int br_host_reset(br_host* h, const char* reason) {
    return guard<int>(0, [&] {
        h->host.reset(reason ? reason : "state_loaded");
        return 1;
    });
}

br_snapshot* br_host_snapshot(const br_host* h) {
    return guard<br_snapshot*>(nullptr, [&] { return new br_snapshot{h->host.snapshot()}; });
}

br_grid* br_host_grid(const br_host* h) {
    return guard<br_grid*>(nullptr, [&]() -> br_grid* {
        auto& g = h->host.grid();
        return g ? new br_grid{*g} : nullptr;
    });
}

int br_host_grid_version(const br_host* h) { return h->host.grid_version(); }

char* br_events_diff(const br_snapshot* prev, const br_snapshot* cur) {
    return guard<char*>(nullptr, [&] {
        return dup(events_json(diff(prev ? prev->snapshot.get() : nullptr, *cur->snapshot)));
    });
}

}  // extern "C"
