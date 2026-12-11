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

#ifdef __cplusplus
}
#endif

#endif
