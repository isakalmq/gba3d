// gbahost: a flat C API over libmgba so a host program (the bridge's MgbaCore) can own the emulator and step it one frame at a time.
//
// The host calls gh_set_keys() then gh_run_frame() and reads memory between
// frames, synchronously, with no sockets or threads involved. Memory is
// exposed as raw pointers to mGBA's own buffers (gh_block), so reading the
// game's state each frame costs nothing.
#include "gbahost.h"

#include <mgba/flags.h>
#include <mgba/core/blip_buf.h>
#include <mgba/core/core.h>
#include <mgba/core/log.h>
#include <mgba/core/interface.h>
#include <mgba-util/vfs.h>
#include <mgba/internal/gba/gba.h>

#include <fcntl.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct gh {
    struct mCore* core;
    color_t* video;
    unsigned width, height;
};

static void quiet_log(struct mLogger* logger, int category, enum mLogLevel level, const char* fmt, va_list args) {
    (void)logger;
    (void)category;
    if (!(level & (mLOG_FATAL | mLOG_ERROR))) { return; }
    fputs("[mgba] ", stderr);
    vfprintf(stderr, fmt, args);
    fputc('\n', stderr);
}

static struct mLogger logger = {.log = quiet_log};

struct gh* gh_open(const char* rom, const char* save) {
    mLogSetDefaultLogger(&logger);
    struct mCore* core = mCoreFind(rom);
    if (!core) { return NULL; }
    if (!core->init(core)) {
        // a failed init frees what it made but not the core itself (deinit would free it)
        free(core);
        return NULL;
    }
    mCoreInitConfig(core, NULL);

    struct gh* h = calloc(1, sizeof(*h));
    if (!h) {
        mCoreConfigDeinit(&core->config);
        core->deinit(core);
        return NULL;
    }
    h->core = core;
    core->desiredVideoDimensions(core, &h->width, &h->height);
    h->video = calloc((size_t)h->width * h->height, sizeof(color_t));
    if (!h->video) {
        gh_close(h);
        return NULL;
    }
    core->setVideoBuffer(core, h->video, h->width);
    // room for several frames of sound at 96 kHz, mGBA's own rate, read every frame
    core->setAudioBufferSize(core, 4096);

    if (!mCoreLoadFile(core, rom)) {
        gh_close(h);
        return NULL;
    }
    if (save) {
        // The core owns the file once it has loaded it. A save that can't be opened or
        // loaded fails the open: running on would lose what the player saves.
        struct VFile* vf = VFileOpen(save, O_CREAT | O_RDWR);
        if (!vf) {
            gh_close(h);
            return NULL;
        }
        if (!core->loadSave(core, vf)) {
            vf->close(vf);
            gh_close(h);
            return NULL;
        }
    }
    core->reset(core);
    return h;
}

void gh_close(struct gh* h) {
    if (!h) { return; }
    mCoreConfigDeinit(&h->core->config);
    h->core->deinit(h->core);
    free(h->video);
    free(h);
}

// GBA key bits: A=0 B=1 Select=2 Start=3 Right=4 Left=5 Up=6 Down=7 R=8 L=9.
void gh_set_keys(struct gh* h, uint32_t keys) { h->core->setKeys(h->core, keys); }

void gh_run_frame(struct gh* h) { h->core->runFrame(h->core); }

uint32_t gh_frame(struct gh* h) { return h->core->frameCounter(h->core); }

// The last rendered frame, width*height pixels of 32-bit XBGR (R in the low byte).
const void* gh_video(struct gh* h, unsigned* width, unsigned* height) {
    *width = h->width;
    *height = h->height;
    return h->video;
}

int gh_color_bits(void) { return (int)(sizeof(color_t) * 8); }

// Pointer to one of mGBA's memory buffers by internal name ("wram", "iwram",
// "palette", "vram", "oam", "cart0", ...). Returns NULL if unknown. (The I/O
// registers aren't one: see gh_io.)
void* gh_block(struct gh* h, const char* name, size_t* size, uint32_t* start) {
    const struct mCoreMemoryBlock* blocks;
    size_t n = h->core->listMemoryBlocks(h->core, &blocks);
    for (size_t i = 0; i < n; ++i) {
        if (strcmp(blocks[i].internalName, name) == 0) {
            *start = blocks[i].start;
            return h->core->getMemoryBlock(h->core, blocks[i].id, size);
        }
    }
    return NULL;
}

// The GBA's I/O registers (0x04000000-0x040003FF) as the game last wrote them, write-only
// ones included (scroll, windows, blending, DMA addresses): mGBA keeps them in its own
// array, which it lists as no memory block, and reading them over the bus gives open bus
// for the write-only ones. NULL if the core isn't a GBA.
void* gh_io(struct gh* h, size_t* size) {
    if (h->core->platform(h->core) != mPLATFORM_GBA) { return NULL; }
    struct GBA* gba = h->core->board;
    *size = sizeof(gba->memory.io);
    return gba->memory.io;
}

void gh_set_clock(struct gh* h, int64_t unix_ms) {
    h->core->rtc.override = RTC_FAKE_EPOCH;
    h->core->rtc.value = unix_ms;
}

void gh_set_audio_rate(struct gh* h, double rate) {
    for (int ch = 0; ch < 2; ++ch) {
        blip_set_rates(h->core->getAudioChannel(h->core, ch), h->core->frequency(h->core), rate);
    }
}

size_t gh_read_audio(struct gh* h, int16_t* out, size_t max) {
    struct blip_t* left = h->core->getAudioChannel(h->core, 0);
    struct blip_t* right = h->core->getAudioChannel(h->core, 1);
    int n = blip_samples_avail(left);
    if ((size_t)n > max) { n = (int)max; }
    // blip_read_samples with stereo set writes every other sample: left then right
    blip_read_samples(left, out, n, 1);
    blip_read_samples(right, out + 1, n, 1);
    return (size_t)n;
}

double gh_frame_rate(struct gh* h) { return (double)h->core->frequency(h->core) / h->core->frameCycles(h->core); }

size_t gh_state_size(struct gh* h) { return h->core->stateSize(h->core); }

int gh_save_state(struct gh* h, void* buffer) { return h->core->saveState(h->core, buffer); }

int gh_load_state(struct gh* h, const void* buffer) { return h->core->loadState(h->core, buffer); }

void gh_poke8(struct gh* h, uint32_t a, uint8_t v) { h->core->rawWrite8(h->core, a, -1, v); }
