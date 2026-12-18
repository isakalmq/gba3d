// The GBA screen model (gba_video.hpp) on hand-made video states, one per kind of trick the
// battle transitions play on the field: scrolling lines, windows, BG0 graphics, new sprites,
// brightness, mosaic, alpha blending and palette fades.
#include <cstring>
#include <functional>
#include <tuple>
#include <vector>

#include "gba_video.hpp"
#include "support.hpp"

using namespace emerald;

namespace {

/// I/O, palette, VRAM, OAM and some EWRAM, set up as the field: the map on BG1-3 (priorities
/// 1-3), BG0 on top and empty, a field palette, the field's sprite (tile 0).
class Video final : public Memory {
public:
    std::vector<uint8_t> io = std::vector<uint8_t>(0x400), pal = std::vector<uint8_t>(0x400),
                         vram = std::vector<uint8_t>(0x18000), oam = std::vector<uint8_t>(0x400),
                         ewram = std::vector<uint8_t>(0x1000);

    Video() {
        reg(gba::DISPCNT, 0x1F40);
        for (int bg = 0; bg < 4; bg++) {
            reg(gba::bg_cnt(bg), bg | (bg == 0 ? 31 << 8 : 0));
            reg(gba::bg_hofs(bg), bg == 0 ? 0 : 8);
        }
        for (int i = 1; i < 13 * 16; i++) color(i, (i * 7 % 31) | (i * 11 % 31) << 5 | (i * 5 % 31) << 10);
        for (int i = 0; i < 128; i++) w16(oam, 8 * i, 0x200);
        sprite(0, 64, 100, 0);
    }

    void reg(int r, int v) { w16(io, r, v); }
    void color(int i, int c) { w16(pal, 2 * i, c); }
    void sprite(int slot, int y, int x, int tile, int prio = 0) {
        w16(oam, 8 * slot, y);
        w16(oam, 8 * slot + 2, x);
        w16(oam, 8 * slot + 4, tile | prio << 10);
    }
    static void w16(std::vector<uint8_t>& b, int at, int v) {
        b[at] = static_cast<uint8_t>(v);
        b[at + 1] = static_cast<uint8_t>(v >> 8);
    }

    bool read(uint32_t a, void* dst, size_t n) override {
        std::vector<uint8_t>* b;
        uint32_t base;
        switch (a >> 24) {
            case 0x02: b = &ewram, base = 0x02000000; break;
            case 0x04: b = &io, base = gba::Io; break;
            case 0x05: b = &pal, base = gba::Palette; break;
            case 0x06: b = &vram, base = gba::Vram; break;
            case 0x07: b = &oam, base = gba::Oam; break;
            default: return false;
        }
        if (a - base + n > b->size()) return false;
        std::memcpy(dst, b->data() + (a - base), n);
        return true;
    }
};

/// What the HBlank handler writes after each line, from a function of the line.
using HBlank = std::function<std::vector<std::pair<int, uint16_t>>(int line)>;

FieldComposite compose(Video& v, const FieldReference& reference, const HBlank& hblank = nullptr) {
    std::vector<HBlankWrite> writes;
    if (hblank)
        for (int line = 0; line < gba::Height; line++)
            for (auto [reg, value] : hblank(line)) writes.push_back({line, reg, value});
    return emerald::compose(v, ScanlineRegisters::read(v, writes), reference, 0b1110, 13);
}

std::tuple<float, float, float, float> F(const FieldComposite& c, int x, int y) {
    size_t i = static_cast<size_t>(y * 240 + x) * 4;
    return {c.field[i], c.field[i + 1], c.field[i + 2], c.field[i + 3]};
}
float weight(const FieldComposite& c, int x, int y) { return std::get<3>(F(c, x, y)); }
int overlay_alpha(const FieldComposite& c, int x, int y) { return c.overlay[static_cast<size_t>(y * 240 + x) * 4 + 3]; }

}  // namespace

TEST_SUITE("video") {
    TEST_CASE("an untouched field is all field") {
        Video v;
        auto c = compose(v, FieldReference::capture(v, 13));
        CHECK(F(c, 10, 20) == std::tuple{10.f, 20.f, 0.f, 1.f});
        CHECK(overlay_alpha(c, 10, 20) == 0);
        CHECK(c.field_fade == ScreenFade{});
    }

    TEST_CASE("lines scrolled by the HBlank handler move the field") {
    // Ripple/Shuffle: BG1-3's vertical scroll per line; Swirl/Wave: horizontal
        Video v;
        auto r = FieldReference::capture(v, 13);
        auto c = compose(v, r, [](int line) {
            return std::vector<std::pair<int, uint16_t>>{{gba::bg_vofs(1), static_cast<uint16_t>(line % 3)},
                                                         {gba::bg_hofs(1), static_cast<uint16_t>(8 - line % 5)}};
        });
        auto [x, y, bright, w] = F(c, 50, 7);
        CHECK(x == 50.f - 6 % 5);   // line 7 got line 6's writes
        CHECK(y == 7.f + 6 % 3);
    }

    TEST_CASE("HBlank DMA into a window wipes the field") {
    // ClockwiseWipe/AngledWipes/Blackhole: WIN0H per line by DMA, the field inside only; a
    // window whose end comes before its start wraps around
        Video v;
        auto r = FieldReference::capture(v, 13);
        v.reg(gba::DISPCNT, 0x1F40 | 0x2000);
        v.reg(gba::WININ, 0x3F);
        v.reg(gba::WINOUT, 0);
        v.reg(gba::WIN0V, 160);
        for (int i = 0; i < 160; i++) Video::w16(v.ewram, 2 * i, i < 80 ? 100 << 8 | 200 : 200 << 8 | 40);
        Video::w16(v.io, gba::DMA0SAD, 0);   // 0x02000000
        Video::w16(v.io, gba::DMA0SAD + 2, 0x0200);
        Video::w16(v.io, gba::DMA0SAD + 4, gba::WIN0H);
        Video::w16(v.io, gba::DMA0SAD + 6, 0x0400);
        Video::w16(v.io, gba::DMA0SAD + 8, 1);
        Video::w16(v.io, gba::DMA0SAD + 10, 0xA240);
        auto c = compose(v, r);
        CHECK(weight(c, 150, 10) == 1.f);
        CHECK(weight(c, 99, 10) == 0.f);
        CHECK(overlay_alpha(c, 99, 10) == 255);
        CHECK(weight(c, 200, 10) == 0.f);
        CHECK(weight(c, 20, 120) == 1.f);   // wrapped: [0, 40) and [200, 240)
        CHECK(weight(c, 210, 120) == 1.f);
        CHECK(weight(c, 100, 120) == 0.f);
    }

    TEST_CASE("BG0 graphics cover the field") {
    // BigPokeball, GridSquares, Mugshots' banners, the legendary and Frontier patterns: tiles on BG0
        Video v;
        auto r = FieldReference::capture(v, 13);
        for (int p = 0; p < 32; p++) v.vram[1 * 32 + p] = 0x11;            // tile 1: every pixel colour 1
        Video::w16(v.vram, 31 * 0x800 + (2 * 32 + 3) * 2, 1 | 14 << 12);  // map (3, 2): tile 1, palette 14
        v.color(14 * 16 + 1, 0x7FFF);
        auto c = compose(v, r);
        CHECK(overlay_alpha(c, 3 * 8 + 4, 2 * 8 + 4) == 255);
        CHECK(weight(c, 3 * 8 + 4, 2 * 8 + 4) == 0.f);
        CHECK(weight(c, 2 * 8 + 4, 2 * 8 + 4) == 1.f);
    }

    TEST_CASE("new sprites cover the field but the field's own don't") {
    // PokeballsTrail's balls, Mugshots' trainer and player: sprites the field didn't have
        Video v;
        for (int p = 0; p < 32; p++) {
            v.vram[0x10000 + p] = 0x11;
            v.vram[0x10000 + 5 * 32 + p] = 0x22;
        }
        auto r = FieldReference::capture(v, 13);
        v.sprite(1, 20, 30, 5);
        auto c = compose(v, r);
        CHECK(overlay_alpha(c, 33, 23) == 255);   // the new 8×8 sprite
        CHECK(weight(c, 103, 67) == 1.f);          // the field's own
    }

    TEST_CASE("brightness per line brightens the field") {
    // WhiteBarsFade: BLDCNT brighten on BG1-3, BLDY per line from the HBlank handler
        Video v;
        auto r = FieldReference::capture(v, 13);
        v.reg(gba::BLDCNT, 0b1110 | 2 << 6);
        auto c = compose(v, r, [](int line) {
            return std::vector<std::pair<int, uint16_t>>{{gba::BLDY, static_cast<uint16_t>(line < 50 ? 8 : 16)}};
        });
        CHECK(std::get<2>(F(c, 10, 20)) == 0.5f);
        CHECK(std::get<2>(F(c, 10, 100)) == 1.f);
        v.reg(gba::BLDCNT, 0b1110 | 3 << 6);
        v.reg(gba::BLDY, 4);
        CHECK(std::get<2>(F(compose(v, r), 10, 20)) == -0.25f);
    }

    TEST_CASE("mosaic shows the field in flat blocks") {
    // Blur: MOSAIC with the mosaic bit on BG1-3
        Video v;
        auto r = FieldReference::capture(v, 13);
        v.reg(gba::MOSAIC, 3 | 3 << 4);   // 4×4 blocks
        for (int bg = 1; bg < 4; bg++) v.reg(gba::bg_cnt(bg), bg | 0x40);
        auto c = compose(v, r);
        CHECK(F(c, 1, 3) == std::tuple{2.f, 2.f, 0.f, -1.f});
        CHECK(F(c, 7, 0) == std::tuple{6.f, 2.f, 0.f, -1.f});
    }

    TEST_CASE("alpha-blended BG0 mixes with the field") {
    // FrontierLogoWave: the logo on BG0 blended over the field
        Video v;
        auto r = FieldReference::capture(v, 13);
        for (int p = 0; p < 32; p++) v.vram[1 * 32 + p] = 0x11;
        Video::w16(v.vram, 31 * 0x800, 1 | 14 << 12);
        v.color(14 * 16 + 1, 0x001F);
        v.reg(gba::BLDCNT, 1 | 1 << 6 | 0b1110 << 8);
        v.reg(gba::BLDALPHA, 8 | 12 << 8);
        auto c = compose(v, r);
        CHECK(weight(c, 3, 3) == 0.75f);
        CHECK(overlay_alpha(c, 3, 3) == 127);
        CHECK(c.overlay[(3 * 240 + 3) * 4] == 255);
    }

    TEST_CASE("palette fades are measured against the reference") {
    // the palette fades and blends the transitions run (FadeScreenBlack, BlendPalettes…)
        Video v;
        auto r = FieldReference::capture(v, 13);
        for (int i = 0; i < 13 * 16; i++) {
            int c = r.palette[i];
            auto ch = [&](int s) { return (((c >> s) & 31) + 31) / 2; };   // halfway to white
            v.color(i, ch(0) | ch(5) << 5 | ch(10) << 10);
        }
        auto fade = compose(v, r).field_fade;
        CHECK(fade.amount >= 0.45f);
        CHECK(fade.amount <= 0.55f);
        CHECK(fade.r > 240);
        CHECK(fade.g > 240);
        CHECK(fade.b > 240);
    }
}
