// The GBA's picture, worked out from its video state (I/O registers line by line, VRAM, OAM,
// palette RAM), to tell a client how the game's screen shows the field while the game reworks
// it (a battle transition): where each screen pixel's field picture comes from, how bright it
// is, and where something else covers it. Nothing here knows which game runs; the game layer
// says which layers are the field and what its HBlank interrupt writes.
#pragma once

#include <array>
#include <cstdint>
#include <set>
#include <vector>

#include "memory.hpp"

namespace emerald {

/// GBA hardware constants: memory regions and I/O register offsets.
namespace gba {
constexpr int Width = 240, Height = 160;
constexpr uint32_t Io = 0x04000000, Palette = 0x05000000, Vram = 0x06000000, Oam = 0x07000000;
constexpr int IoSize = 0x400;

// I/O register offsets (bytes from Io)
constexpr int DISPCNT = 0x00, BG0CNT = 0x08, BG0HOFS = 0x10, BG0VOFS = 0x12;
constexpr int WIN0H = 0x40, WIN1H = 0x42, WIN0V = 0x44, WIN1V = 0x46, WININ = 0x48, WINOUT = 0x4A;
constexpr int MOSAIC = 0x4C, BLDCNT = 0x50, BLDALPHA = 0x52, BLDY = 0x54;
constexpr int DMA0SAD = 0xB0, DmaStride = 12;
constexpr int VideoRegs = 0x30;   // halfwords of video registers (0x00-0x5F) a line keeps

constexpr int bg_cnt(int bg) { return BG0CNT + 2 * bg; }
constexpr int bg_hofs(int bg) { return BG0HOFS + 4 * bg; }
constexpr int bg_vofs(int bg) { return BG0VOFS + 4 * bg; }

struct Rgb {
    uint8_t r = 0, g = 0, b = 0;
};
/// A 15-bit BGR colour as 8-bit R, G, B.
constexpr Rgb rgb(int c) {
    return {static_cast<uint8_t>((c & 31) * 255 / 31), static_cast<uint8_t>(((c >> 5) & 31) * 255 / 31),
            static_cast<uint8_t>(((c >> 10) & 31) * 255 / 31)};
}
}  // namespace gba

/// How far the screen (or the field) is faded, and to what colour.
struct ScreenFade {
    float amount = 0;
    uint8_t r = 0, g = 0, b = 0;
    bool operator==(const ScreenFade&) const = default;
};

/// A write the game's HBlank interrupt makes after `line` is drawn (for the next line).
struct HBlankWrite {
    int line = 0;
    int reg = 0;
    uint16_t value = 0;
};

/// The video registers as each of the 160 lines was drawn. The values in I/O memory after a
/// frame are the ones the frame ended with; a register that HBlank DMA or the HBlank interrupt
/// rewrites line by line got each line's value at the HBlank before it.
struct ScanlineRegisters {
    std::array<std::array<uint16_t, gba::VideoRegs>, gba::Height> lines{};

    uint16_t at(int line, int reg) const { return lines[line][reg >> 1]; }

    /// `hblank`: what the game's HBlank interrupt writes after each line (none if it has no
    /// HBlank handler).
    static ScanlineRegisters read(Memory& mem, const std::vector<HBlankWrite>& hblank = {});
};

/// The field as it was before the game started reworking the screen: the field layers'
/// scroll, the field's background palettes, and the sprite tiles on screen (the field's own
/// sprites; sprites added later are the game's, drawn over it).
struct FieldReference {
    std::array<uint16_t, 8> scroll{};   // HOFS, VOFS of BG0-3
    std::vector<uint16_t> palette;      // the field's background colours
    std::set<int> obj_tiles;

    static FieldReference capture(Memory& mem, int field_palettes);
};

/// How the game's screen shows the field while the game reworks it, pixel by pixel (Width x
/// Height, row by row). `field`, 4 floats a pixel: the screen position (x, y) of the untouched
/// field picture this pixel shows; its brightness change (-1 black ... 0 ... 1 white); and its
/// weight (0 = no field; negative = a mosaic block, shown flat). `overlay`, RGBA a pixel:
/// alpha 255 is the game's own pixel, whole; below that the colour at that weight.
struct FieldComposite {
    int width = gba::Width, height = gba::Height;
    std::vector<float> field;
    std::vector<uint8_t> overlay;
    ScreenFade field_fade;

    bool field_visible() const;
};

/// `field_bgs`: bit mask of the backgrounds that are the field. `field_palettes`: how many
/// background palettes the field uses, from 0.
FieldComposite compose(Memory& mem, const ScanlineRegisters& regs, const FieldReference& reference, int field_bgs,
                       int field_palettes);

/// How far the field's background palettes have been faded since the reference, and to what
/// colour: the fit of every colour c = r + a(k - r) (a fade by a toward k, as the game's
/// palette fades and blends do) over the colours that were there.
ScreenFade field_fade(const uint16_t* pal, size_t pal_len, const FieldReference& reference, int field_palettes);

}  // namespace emerald
