// gbahost: a flat C API over libmgba, so a host program can own the emulator and step it
// one frame at a time. See gbahost.c. Nothing here knows which game runs.
#ifndef GBAHOST_H
#define GBAHOST_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

struct gh;

// Open `rom`. If `save` is non-NULL, battery saves are read from and written to that file
// (created if missing). Returns NULL on failure, also when the save can't be opened or loaded.
struct gh* gh_open(const char* rom, const char* save);
void gh_close(struct gh* h);

// GBA key bits: A=0 B=1 Select=2 Start=3 Right=4 Left=5 Up=6 Down=7 R=8 L=9.
void gh_set_keys(struct gh* h, uint32_t keys);
void gh_run_frame(struct gh* h);
uint32_t gh_frame(struct gh* h);

// The last rendered frame, width*height pixels of 32-bit XBGR (R in the low byte).
const void* gh_video(struct gh* h, unsigned* width, unsigned* height);
int gh_color_bits(void);

// Pointer to one of mGBA's memory buffers by internal name ("wram", "iwram", "palette",
// "vram", "oam", "cart0", ...), its size and its bus address. NULL if unknown.
void* gh_block(struct gh* h, const char* name, size_t* size, uint32_t* start);
// The I/O registers (0x04000000-0x040003FF) as the game last wrote them. NULL if not a GBA.
void* gh_io(struct gh* h, size_t* size);

// Start the cartridge's real-time clock at `unix_ms` (milliseconds since 1970) and run it on
// emulated time, frame by frame, instead of the computer's clock, so runs repeat exactly.
// Savestates keep the setting. By default the clock follows the computer's.
void gh_set_clock(struct gh* h, int64_t unix_ms);

// The game's sound: 16-bit stereo, resampled to `rate` samples per second of emulated time
// (the default is mGBA's own). Change it at any time, e.g. a little every frame to keep a
// player's buffer level.
void gh_set_audio_rate(struct gh* h, double rate);
// Move up to `max` stereo frames of the sound made since the last call into `out` (left and
// right interleaved) and return how many were written. Read it every frame: a full buffer
// drops what the game plays next.
size_t gh_read_audio(struct gh* h, int16_t* out, size_t max);
// Emulated frames per second of emulated time (about 59.73 for the GBA).
double gh_frame_rate(struct gh* h);

void gh_poke8(struct gh* h, uint32_t a, uint8_t v);
size_t gh_state_size(struct gh* h);
int gh_save_state(struct gh* h, void* buffer);
int gh_load_state(struct gh* h, const void* buffer);

#ifdef __cplusplus
}
#endif

#endif
