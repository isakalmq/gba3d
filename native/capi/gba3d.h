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

#ifdef __cplusplus
}
#endif

#endif
