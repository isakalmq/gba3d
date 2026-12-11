/* gba3d: the C API of the native bridge (libgba3d), for hosts in other languages. The
 * emulator half (gh_*) is declared in host/gbahost.h and exported from the same library.
 *
 * Errors: a function that fails returns NULL (or 0) and leaves a message for
 * br_last_error(), which stays valid until the next call on the same thread. Strings the
 * library returns are UTF-8 and owned by the caller: release them with br_free. */
#ifndef GBA3D_H
#define GBA3D_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#if defined(_WIN32)
#define BR_API __declspec(dllexport)
#else
#define BR_API __attribute__((visibility("default")))
#endif

typedef struct br_data br_data;

/* The message of the last failure on this thread, "" if none. */
BR_API const char* br_last_error(void);
BR_API void br_free(void* p);

/* Game data from the text of a data file (bridge/data/bpee.json). */
BR_API br_data* br_data_new(const char* json, size_t len);
BR_API void br_data_free(br_data* d);

/* Decode game-encoded text until EOS, `len` bytes, or `stop` bytes if stop >= 0. */
BR_API char* br_text_decode(const br_data* d, const uint8_t* bytes, size_t len, int64_t stop);

/* -- memory ---------------------------------------------------------------------------
 * What the bridge reads the game from: an emulator opened with gh_open, or callbacks. */
typedef struct br_memory br_memory;
struct gh;

typedef struct br_core_callbacks {
    void* ctx;
    /* copy n bytes at address into dst; 1 if read, 0 if not */
    int (*read)(void* ctx, uint32_t address, uint32_t n, uint8_t* dst);
    void (*set_keys)(void* ctx, uint32_t keys);   /* may be NULL for memory only */
    void (*run_frame)(void* ctx);
    uint32_t (*frame)(void* ctx);
} br_core_callbacks;

/* Over an emulator; it must outlive the memory. */
BR_API br_memory* br_memory_mgba(struct gh* h);
BR_API br_memory* br_memory_callbacks(const br_core_callbacks* cb);
BR_API void br_memory_free(br_memory* m);

/* -- map grid --------------------------------------------------------------------------
 * Buffer coordinates (map coordinates + 7). A grid refers to its data, which must outlive it. */
typedef struct br_grid br_grid;
typedef struct br_grid_reader br_grid_reader;

/* A grid from its parts (copied). border: 4 blocks, or NULL for none. */
BR_API br_grid* br_grid_new(const br_data* d, const uint16_t* blocks, const uint8_t* behaviors, int width,
                            int height, int connections, uint32_t primary_tileset, const uint16_t* border);
BR_API void br_grid_free(br_grid* g);
BR_API void br_grid_info(const br_grid* g, int* width, int* height, int* connections, uint32_t* primary_tileset,
                         uint16_t* border4);
BR_API const uint16_t* br_grid_blocks(const br_grid* g);
BR_API const uint8_t* br_grid_behaviors(const br_grid* g);
BR_API int br_grid_collision(const br_grid* g, int bx, int by);
BR_API int br_grid_elevation(const br_grid* g, int bx, int by);
BR_API int br_grid_behavior(const br_grid* g, int bx, int by);
BR_API int br_grid_metatile(const br_grid* g, int bx, int by);
BR_API int br_grid_drawn_metatile(const br_grid* g, int bx, int by);
BR_API int br_grid_defined(const br_grid* g, int bx, int by);

BR_API br_grid_reader* br_grid_reader_new(const br_data* d);
BR_API void br_grid_reader_free(br_grid_reader* r);
/* The grid in memory now; NULL with br_last_error() "" while there is no map, or on failure. */
BR_API br_grid* br_grid_read(br_grid_reader* r, br_memory* m);

/* -- map features ----------------------------------------------------------------------
 * Kinds, ledge shapes and directions have the values of map_features.hpp and data.hpp. */
typedef struct br_feature {
    int32_t kind, x, y, mirrored, facing, ledge;
} br_feature;

/* Features in map coordinates; *count of them, release with br_free. */
BR_API br_feature* br_features_find(const br_grid* g, int margin, size_t* count);
BR_API br_feature* br_ledges_find(const br_grid* g, size_t* count);
BR_API int br_feature_is_tree_tile(const br_grid* g, int x, int y);
BR_API int br_feature_is_flower_tile(const br_grid* g, int x, int y);
BR_API int br_feature_is_sign_tile(const br_grid* g, int x, int y);
BR_API int br_feature_is_plain_grass(const br_grid* g, int x, int y);
BR_API int br_feature_is_grass(const br_data* d, int behavior);
BR_API int br_feature_is_building(int kind);
BR_API void br_feature_block_size(int kind, int* width, int* height);
/* The buildings features are matched against: cells is width x height metatile ids by row,
 * -1 for any. 0 if i is out of range. */
BR_API size_t br_building_count(void);
BR_API int br_building(size_t i, int* kind, int* width, int* height, int* mirrored, const int** cells);
BR_API int br_ledge_ccw(int dir);
/* A ledge piece's ports as (port, drop) pairs into out (room for 2 pairs); the number of ports. */
BR_API size_t br_ledge_ports(int shape, int facing, int* out);

/* -- GBA video ---------------------------------------------------------------------------
 * How the screen shows the field while the game reworks it (gba_video.hpp). */
typedef struct br_field_reference br_field_reference;

typedef struct br_fade {
    float amount;
    uint8_t r, g, b, pad;
} br_fade;

/* A write the game's HBlank interrupt makes after `line` is drawn. */
typedef struct br_hblank_write {
    int32_t line, reg;
    uint16_t value, pad;
} br_hblank_write;

#define BR_GBA_WIDTH 240
#define BR_GBA_HEIGHT 160
#define BR_VIDEO_REGS 0x30 /* halfwords of video registers a line keeps */

/* The video registers of each line into out (BR_GBA_HEIGHT x BR_VIDEO_REGS); 0 on failure. */
BR_API int br_scanlines_read(br_memory* m, const br_hblank_write* writes, size_t n, uint16_t* out);

BR_API br_field_reference* br_field_reference_capture(br_memory* m, int field_palettes);
BR_API br_field_reference* br_field_reference_new(const uint16_t* scroll8, const uint16_t* palette, size_t palette_len,
                                                  const int32_t* obj_tiles, size_t obj_tiles_len);
BR_API void br_field_reference_free(br_field_reference* r);
/* The reference's parts, valid while it lives. */
BR_API void br_field_reference_get(const br_field_reference* r, uint16_t* scroll8, const uint16_t** palette,
                                   size_t* palette_len, const int32_t** obj_tiles, size_t* obj_tiles_len);

/* field: BR_GBA_WIDTH x BR_GBA_HEIGHT x 4 floats, overlay: x 4 bytes. 0 on failure. */
BR_API int br_compose(br_memory* m, const uint16_t* scanlines, const br_field_reference* r, int field_bgs,
                      int field_palettes, float* field, uint8_t* overlay, br_fade* fade);
BR_API void br_field_fade(const uint16_t* palette, size_t len, const br_field_reference* r, int field_palettes,
                          br_fade* out);

/* -- snapshots ---------------------------------------------------------------------------
 * The game's state on one frame (snapshot.hpp). */
typedef struct br_snapshot br_snapshot;

/* Read the snapshot now. prev: the previous snapshot if the game ran on from it, or NULL. */
BR_API br_snapshot* br_snapshot_read(const br_data* d, br_memory* m, uint32_t frame, const br_snapshot* prev);
BR_API void br_snapshot_free(br_snapshot* s);
/* The snapshot as JSON (see snapshot_json), without its field composite. */
BR_API char* br_snapshot_json(const br_snapshot* s);
/* The snapshot's field composite, valid while it lives: 0 if it has none. */
BR_API int br_snapshot_composite(const br_snapshot* s, const float** field, const uint8_t** overlay, br_fade* fade);
/* 1 if the game finished its frame, 0 if not, -1 on failure. */
BR_API int br_frame_finished(const br_data* d, br_memory* m);
BR_API int br_dialogue_frame_shown(const br_data* d, br_memory* m);
/* What a field message box holds: the last `lines` lines of the page being printed. */
BR_API char* br_text_box(const char* shown, int waiting, int lines);

/* -- the host loop ----------------------------------------------------------------------
 * Raw keys and intents in, one frame, snapshot and events out (host.hpp). A host borrows its
 * data and its core (a memory from br_memory_mgba, or callbacks with set_keys, run_frame and
 * frame), which must outlive it. */
typedef struct br_host br_host;

typedef struct br_intent_args {
    int32_t kind; /* IntentKind */
    int32_t x, y;
    int32_t has_local_id, local_id;
    int32_t direction;
    int32_t until_closed;
    int32_t index;
    uint32_t buttons;
    int32_t frames;
} br_intent_args;

BR_API br_host* br_host_new(const br_data* d, br_memory* core, int check_rom);
BR_API void br_host_free(br_host* h);
/* Queue an intent under the caller's id. 0 on failure. */
BR_API int br_host_submit(br_host* h, int32_t id, const br_intent_args* args, int replace);
BR_API void br_host_cancel(br_host* h, const char* reason);
BR_API int br_host_busy(const br_host* h);
/* 1 and the running intent's id, or 0 if none runs. */
BR_API int br_host_current(const br_host* h, int32_t* id);
BR_API void br_host_set_raw_keys(br_host* h, uint32_t keys);
BR_API uint32_t br_host_raw_keys(const br_host* h);
/* Run one frame. The result as JSON: {"held", "keys", "events", "finished": [ids],
 * "current": id or null, "gridVersion", "updates": [[id, status, reason], ...]}. */
BR_API char* br_host_step(br_host* h, int has_raw, uint32_t raw);
/* The intents' status changes since the last call, as JSON [[id, status, reason], ...]. */
BR_API char* br_host_take_updates(br_host* h);
/* After the core's state was replaced: cancel what runs (reason) and read the game afresh. */
BR_API int br_host_reset(br_host* h, const char* reason);
BR_API br_snapshot* br_host_snapshot(const br_host* h);
/* The current grid (a copy), or NULL with br_last_error() "" if there is none. */
BR_API br_grid* br_host_grid(const br_host* h);
BR_API int br_host_grid_version(const br_host* h);
/* The events between two snapshots (prev may be NULL), as JSON (see events_json). */
BR_API char* br_events_diff(const br_snapshot* prev, const br_snapshot* cur);

#ifdef __cplusplus
}
#endif

#endif
