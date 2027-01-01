#include "gba_video.hpp"

#include <algorithm>
#include <climits>
#include <cmath>
#include <optional>
#include <utility>

#include "cells.hpp"

namespace emerald {

using namespace gba;

namespace {

uint16_t le16(const std::vector<uint8_t>& b, size_t i) { return static_cast<uint16_t>(b[i] | b[i + 1] << 8); }

/// A DMA channel running at HBlank into video registers. A transfer of `count` units goes
/// from the source (which moves on with each unit, as DMA_SRC_INC) to the destination
/// register (fixed, or moving on and reloaded each time).
struct HBlankDma {
    uint32_t sad, dad;
    int count, unit, dest_mode, src_mode;

    /// What the transfer after line n writes, into line.
    void apply(Memory& mem, int n, std::array<uint16_t, VideoRegs>& line) const {
        for (int i = 0; i < count; i++) {
            uint32_t s = src_mode == 2   ? sad
                         : src_mode == 1 ? sad - static_cast<uint32_t>((n * count + i) * unit)
                                         : sad + static_cast<uint32_t>((n * count + i) * unit);
            int d = static_cast<int>(dad - Io) + (dest_mode == 2 ? 0 : dest_mode == 1 ? -i * unit : i * unit);
            uint8_t v[4];
            if (!mem.read(s, v, unit)) break;   // a source the bridge can't read
            auto put = [&](int reg, uint16_t value) {
                if (reg >= 0 && reg < 2 * VideoRegs) line[reg >> 1] = value;
            };
            put(d, static_cast<uint16_t>(v[0] | v[1] << 8));
            if (unit == 4) put(d + 2, static_cast<uint16_t>(v[2] | v[3] << 8));
        }
    }
};

std::vector<HBlankDma> hblank_dmas(Memory& mem) {
    std::vector<HBlankDma> out;
    for (int ch = 0; ch < 4; ch++) {
        uint32_t b = Io + DMA0SAD + static_cast<uint32_t>(ch * DmaStride);
        uint32_t sad = mem.u32(b), dad = mem.u32(b + 4);
        int count = mem.u16(b + 8), cnt = mem.u16(b + 10);
        bool enabled = (cnt & 0x8000) != 0, hblank = ((cnt >> 12) & 3) == 2, wide = (cnt & 0x400) != 0;
        int dest_mode = (cnt >> 5) & 3, src_mode = (cnt >> 7) & 3;
        if (!enabled || !hblank || dad < Io || dad >= Io + 0x60) continue;
        if (count == 0) count = ch == 3 ? 0x10000 : 0x4000;
        count = std::min(count, 8);
        out.push_back({sad, dad, count, wide ? 4 : 2, dest_mode, src_mode});
    }
    return out;
}

constexpr int Bd = 5, Obj = 4;   // layer bits in BLDCNT and the window masks: BG0-3, OBJ, backdrop

void game_pixel(std::vector<uint8_t>& overlay, size_t i) { overlay[4 * i + 3] = 255; }

void set_overlay(std::vector<uint8_t>& overlay, size_t i, int color, float weight) {
    auto c = rgb(color);
    overlay[4 * i] = c.r;
    overlay[4 * i + 1] = c.g;
    overlay[4 * i + 2] = c.b;
    overlay[4 * i + 3] = static_cast<uint8_t>(std::clamp(static_cast<int>(std::nearbyint(weight * 254)), 0, 254));
}

void set_field(std::vector<float>& field, size_t i, float sx, float sy, float bright, float weight) {
    field[4 * i] = sx;
    field[4 * i + 1] = sy;
    field[4 * i + 2] = bright;
    field[4 * i + 3] = weight;
}

struct FieldPos {
    float x, y;
    bool flat;
};

/// Where on the untouched field picture a field pixel comes from: the scroll the game gives
/// the line, against the reference; with mosaic, the block's centre.
FieldPos field_pos(const ScanlineRegisters& regs, const FieldReference& ref, int y, int x, int bg, int mos_w,
                   int mos_h) {
    bool mosaic = (regs.at(y, bg_cnt(bg)) & 0x40) != 0 && (mos_w > 1 || mos_h > 1);
    auto delta = [](int now, int then) {
        int d = (now - then) & 0x1FF;
        return d >= 256 ? d - 512 : d;
    };
    int dx = delta(regs.at(y, bg_hofs(bg)), ref.scroll[2 * bg]);
    int dy = delta(regs.at(y, bg_vofs(bg)), ref.scroll[2 * bg + 1]);
    if (!mosaic) return {static_cast<float>(x + dx), static_cast<float>(y + dy), false};
    int mx = x - x % mos_w, my = y - y % mos_h;
    return {mx + mos_w / 2.0f + dx, my + mos_h / 2.0f + dy, true};
}

/// A window on one line, as mGBA draws it: X1..X2 and Y1..Y2 (end exclusive), clamped to the
/// screen, wrapping around when the end comes before the start.
struct Window {
    bool on = false;
    int hs = 0, he = 0;

    Window(int h, int v, int y, bool enabled) {
        if (!enabled) return;
        auto clamp = [](int reg, int size, int& start, int& end) {
            end = reg & 0xFF;
            start = reg >> 8;
            if (start > size && start > end) start = 0;
            if (end > size) {
                end = size;
                if (start > size) start = size;
            }
        };
        int vs, ve;
        clamp(v, Height, vs, ve);
        bool in_v = ve >= vs ? y >= vs && y < ve : !(y >= ve && y < vs);
        if (!in_v) return;
        clamp(h, Width, hs, he);
        on = true;
    }

    bool contains(int x) const {
        if (!on) return false;
        return he >= hs ? x >= hs && x < he : x < he || x >= hs;
    }
};

/// BG0's colour at a screen pixel, or nothing where it's transparent: a text background
/// (tile map entries of tile, flips and palette), 4 or 8 bits a pixel.
std::optional<int> bg0_pixel(const std::vector<uint8_t>& vram, const std::vector<uint16_t>& pal,
                             const ScanlineRegisters& regs, int y, int x, int cnt, int mos_w, int mos_h) {
    if ((cnt & 0x40) != 0) {
        x -= x % mos_w;
        y -= y % mos_h;
    }
    int px = (x + regs.at(y, BG0HOFS)) & 0x1FF, py = (y + regs.at(y, BG0VOFS)) & 0x1FF;
    int size = (cnt >> 14) & 3;
    int w = size == 1 || size == 3 ? 512 : 256, h = size == 2 || size == 3 ? 512 : 256;
    px &= w - 1;
    py &= h - 1;
    int screen_base = ((cnt >> 8) & 31) * 0x800, char_base = ((cnt >> 2) & 3) * 0x4000;
    // 32x32-tile screen blocks: right, then below
    int block = (px >> 8) + (w == 512 ? 2 : 1) * (py >> 8);
    size_t entry_at = screen_base + block * 0x800 + (((py & 255) >> 3) * 32 + ((px & 255) >> 3)) * 2;
    if (entry_at + 1 >= vram.size()) return std::nullopt;
    int entry = vram[entry_at] | vram[entry_at + 1] << 8;
    int tx = px & 7, ty = py & 7;
    if ((entry & 0x400) != 0) tx = 7 - tx;
    if ((entry & 0x800) != 0) ty = 7 - ty;
    int tile = entry & 0x3FF;
    if ((cnt & 0x80) != 0) {
        int at = char_base + tile * 64 + ty * 8 + tx;
        if (at >= 0x10000) return std::nullopt;
        int index = vram[at];
        if (index == 0) return std::nullopt;
        return pal[index];
    }
    int at4 = char_base + tile * 32 + ty * 4 + tx / 2;
    if (at4 >= 0x10000) return std::nullopt;
    int index = (vram[at4] >> ((tx & 1) * 4)) & 15;
    if (index == 0) return std::nullopt;
    return pal[((entry >> 12) & 15) * 16 + index];
}

constexpr std::pair<int, int> ObjSizes[3][4] = {
    {{8, 8}, {16, 16}, {32, 32}, {64, 64}},
    {{16, 8}, {32, 8}, {32, 16}, {64, 32}},
    {{8, 16}, {8, 32}, {16, 32}, {32, 64}},
};

struct ObjPixel {
    int color = -1, prio = 0;
};

/// A sprite, as its OAM entry says (GBATEK, "LCD OBJ - OAM Attributes").
struct Sprite {
    int x, y, width, height;   // of its picture, and where its box starts on the screen
    int box_width, box_height;
    int tile, palette, prio;
    bool eight;   // bits a pixel, not four
    int tiles_across;   // from a row of its tiles to the next
    bool affine, hflip, vflip;
    std::array<int16_t, 4> turn{256, 0, 0, 256};   // PA-PD, if it is affine

    /// The one at index i, if it is shown and a picture.
    static std::optional<Sprite> read(const std::vector<uint8_t>& oam, int i, bool one_d) {
        const int a0 = le16(oam, 8 * i), a1 = le16(oam, 8 * i + 2), a2 = le16(oam, 8 * i + 4);
        const bool affine = (a0 & 0x100) != 0, second = (a0 & 0x200) != 0;   // second: double size, or hidden
        const int shape = (a0 >> 14) & 3;
        constexpr int ObjWindow = 2;
        if ((!affine && second) || ((a0 >> 10) & 3) == ObjWindow || shape == 3) return std::nullopt;
        const auto [w, h] = ObjSizes[shape][(a1 >> 14) & 3];
        const int box = affine && second ? 2 : 1;
        const int x = a1 & 0x1FF, y = a0 & 0xFF;
        Sprite s;
        s.x = x >= Width ? x - 512 : x, s.y = y >= Height ? y - 256 : y;
        s.width = w, s.height = h, s.box_width = box * w, s.box_height = box * h;
        s.tile = a2 & 0x3FF, s.prio = (a2 >> 10) & 3, s.palette = (a2 >> 12) & 15;
        s.eight = (a0 & 0x2000) != 0;
        s.tiles_across = one_d ? w / 8 * (s.eight ? 2 : 1) : 32;
        s.affine = affine, s.hflip = !affine && (a1 & 0x1000) != 0, s.vflip = !affine && (a1 & 0x2000) != 0;
        if (affine)
            for (int k = 0; k < 4; k++) s.turn[k] = static_cast<int16_t>(le16(oam, 32 * ((a1 >> 9) & 31) + 8 * k + 6));
        return s;
    }

    /// The pixel of its picture that a pixel of its box shows.
    std::optional<std::pair<int, int>> picture(int bx, int by) const {
        if (!affine) return std::pair{hflip ? width - 1 - bx : bx, vflip ? height - 1 - by : by};
        const int cx = bx - box_width / 2, cy = by - box_height / 2;
        const int tx = ((turn[0] * cx + turn[1] * cy) >> 8) + width / 2;
        const int ty = ((turn[2] * cx + turn[3] * cy) >> 8) + height / 2;
        return Cells{width, height}.has(tx, ty) ? std::optional(std::pair{tx, ty}) : std::nullopt;
    }

    /// The colour of a pixel of its picture, as an index into the palettes; 0: transparent.
    int colour(const std::vector<uint8_t>& vram, int tx, int ty) const {
        const int t = tile + (ty / 8) * tiles_across + (tx / 8) * (eight ? 2 : 1);
        const size_t start = 0x10000 + (t & 0x3FF) * 32;
        const size_t at = start + (eight ? (ty & 7) * 8 + (tx & 7) : (ty & 7) * 4 + (tx & 7) / 2);
        if (at >= vram.size()) return 0;
        const int index = eight ? vram[at] : (vram[at] >> ((tx & 1) * 4)) & 15;
        return index == 0 ? 0 : 0x100 + (eight ? 0 : palette * 16) + index;
    }
};

/// The sprites that aren't the field's (their tiles weren't on screen in the reference):
/// each screen pixel's colour from the frontmost one there, and its priority; (-1, 0) where
/// none is.
std::vector<ObjPixel> sprite_layer(Memory& mem, const std::vector<uint8_t>& vram, const std::vector<uint16_t>& pal,
                                   const FieldReference& ref, const ScanlineRegisters& regs) {
    constexpr Cells Screen{Width, Height};
    std::vector<ObjPixel> out(Screen.count());
    const auto oam = mem.bytes(Oam, 0x400);
    const bool one_d = (regs.at(0, DISPCNT) & 0x40) != 0;
    // backwards, so the lower OAM index (in front) is drawn last
    for (int i = 127; i >= 0; i--) {
        const auto s = Sprite::read(oam, i, one_d);
        if (!s || ref.obj_tiles.contains(s->tile)) continue;
        Screen.each_in(s->x, s->y, s->x + s->box_width - 1, s->y + s->box_height - 1, [&](int x, int y) {
            const auto at = s->picture(x - s->x, y - s->y);
            if (const int c = at ? s->colour(vram, at->first, at->second) : 0) out[Screen.at(x, y)] = {pal[c], s->prio};
        });
    }
    return out;
}

/// Gauss-Jordan with partial pivoting on a 4x5 augmented matrix.
std::optional<std::array<double, 4>> solve(std::array<std::array<double, 5>, 4> m) {
    constexpr int N = 4;
    for (int col = 0; col < N; col++) {
        int piv = col;
        for (int r = col + 1; r < N; r++)
            if (std::abs(m[r][col]) > std::abs(m[piv][col])) piv = r;
        if (std::abs(m[piv][col]) < 1e-9) return std::nullopt;
        std::swap(m[col], m[piv]);
        for (int r = 0; r < N; r++) {
            if (r == col) continue;
            double f = m[r][col] / m[col][col];
            for (int c = col; c <= N; c++) m[r][c] -= f * m[col][c];
        }
    }
    std::array<double, 4> x{};
    for (int i = 0; i < N; i++) x[i] = m[i][N] / m[i][i];
    return x;
}

/// What can be seen at a pixel: a layer's, or the backdrop.
struct Seen {
    int key = INT_MAX, layer = Bd;   // the lower key is in front
    std::optional<int> colour;       // none: the field's own
};

/// The frontmost two, which the hardware blends.
struct FrontTwo {
    Seen top, second;
    explicit FrontTwo(int backdrop) : top{INT_MAX, Bd, backdrop}, second(top) {}
    void offer(const Seen& s) {
        if (s.key < top.key) second = std::exchange(top, s);
        else if (s.key < second.key) second = s;
    }
};

/// One line of the screen, by the registers it was drawn with.
class ScreenLine {
    enum class Blend { None, Alpha, Brighten, Darken };
    const ScanlineRegisters& regs_;
    const FieldReference& reference_;
    const int y_, dispcnt_, bldcnt_, mosaic_w_, mosaic_h_, bg0cnt_;
    const bool windows_, bg0_;
    const Window win0_, win1_;
    int field_bg_ = -1, field_prio_ = 99;   // the field's top background

    Blend blend() const { return static_cast<Blend>((bldcnt_ >> 6) & 3); }
    /// A blending weight (0 to 1): five bits, in sixteenths.
    static float weight(int bits) { return std::min(bits & 31, 16) / 16.0f; }
    float top_weight() const { return weight(regs_.at(y_, BLDALPHA)); }
    float second_weight() const { return weight(regs_.at(y_, BLDALPHA) >> 8); }

    /// The layers the windows let through at x, and (bit 5) whether they blend. (The OBJ window isn't modelled.)
    int mask(int x) const {
        if (!windows_) return 0x3F;
        if (win0_.contains(x)) return regs_.at(y_, WININ) & 0x3F;
        if (win1_.contains(x)) return (regs_.at(y_, WININ) >> 8) & 0x3F;
        return regs_.at(y_, WINOUT) & 0x3F;
    }

    void put_field(FieldComposite& out, int x, float bright, float weight) const {
        const auto p = field_pos(regs_, reference_, y_, x, field_bg_, mosaic_w_, mosaic_h_);
        set_field(out.field, Cells{Width, Height}.at(x, y_), p.x, p.y, bright, p.flat ? -weight : weight);
    }

public:
    ScreenLine(const ScanlineRegisters& regs, const FieldReference& reference, int y, int field_bgs)
        : regs_(regs),
          reference_(reference),
          y_(y),
          dispcnt_(regs.at(y, DISPCNT)),
          bldcnt_(regs.at(y, BLDCNT)),
          mosaic_w_((regs.at(y, MOSAIC) & 15) + 1),
          mosaic_h_(((regs.at(y, MOSAIC) >> 4) & 15) + 1),
          bg0cnt_(regs.at(y, BG0CNT)),
          windows_((dispcnt_ & 0xE000) != 0),
          bg0_((field_bgs & 1) == 0 && (dispcnt_ & 0x100) != 0),
          win0_(regs.at(y, WIN0H), regs.at(y, WIN0V), y, (dispcnt_ & 0x2000) != 0),
          win1_(regs.at(y, WIN1H), regs.at(y, WIN1V), y, (dispcnt_ & 0x4000) != 0) {
        for (int bg = 0; bg < 4; bg++) {
            if ((field_bgs & (1 << bg)) == 0 || (dispcnt_ & (0x100 << bg)) == 0) continue;
            const int prio = regs.at(y, bg_cnt(bg)) & 3;
            if (prio < field_prio_) field_bg_ = bg, field_prio_ = prio;
        }
    }

    bool blank() const { return (dispcnt_ & 0x80) != 0; }

    FrontTwo look(const std::vector<uint8_t>& vram, const std::vector<uint16_t>& pal, const ObjPixel& obj,
                  int x) const {
        const int shown = mask(x);
        FrontTwo out(pal[0]);
        if (field_bg_ >= 0 && (shown & (1 << field_bg_)) != 0)
            out.offer({field_prio_ * 8 + 1 + field_bg_, field_bg_, std::nullopt});
        if (bg0_ && (shown & 1) != 0)
            if (auto c = bg0_pixel(vram, pal, regs_, y_, x, bg0cnt_, mosaic_w_, mosaic_h_))
                out.offer({(bg0cnt_ & 3) * 8 + 1, 0, c});
        if ((dispcnt_ & 0x1000) != 0 && (shown & (1 << Obj)) != 0 && obj.color >= 0)
            out.offer({obj.prio * 8, Obj, obj.color});
        return out;
    }

    /// The pixel as the field's picture with a colour over it, or the game's own.
    void put(FieldComposite& out, int x, const FrontTwo& front) const {
        const auto& [top, second] = front;
        const size_t i = Cells{Width, Height}.at(x, y_);
        const bool effects = (mask(x) & 0x20) != 0 && (bldcnt_ & (1 << top.layer)) != 0;
        const Blend how = effects ? blend() : Blend::None;
        const bool blended = how == Blend::Alpha && (bldcnt_ & (0x100 << second.layer)) != 0;
        if (!top.colour) {
            if (blended && second.colour) {
                put_field(out, x, 0, top_weight());
                set_overlay(out.overlay, i, *second.colour, second_weight());
                return;
            }
            const float bright = weight(regs_.at(y_, BLDY));
            put_field(out, x, how == Blend::Brighten ? bright : how == Blend::Darken ? -bright : 0, 1);
        } else if (blended && !second.colour) {
            put_field(out, x, 0, second_weight());
            set_overlay(out.overlay, i, *top.colour, top_weight());
        } else game_pixel(out.overlay, i);
    }
};

}  // namespace

ScanlineRegisters ScanlineRegisters::read(Memory& mem, const std::vector<HBlankWrite>& hblank) {
    auto io = mem.bytes(Io, 0x60);   // the video registers
    ScanlineRegisters regs;
    auto dmas = hblank_dmas(mem);
    // the HBlank interrupt's writes, by the line after which they happen
    std::vector<std::vector<std::pair<int, uint16_t>>> by_line(Height);
    for (auto& w : hblank)
        if (w.line >= 0 && w.line < Height) by_line[w.line].push_back({w.reg, w.value});
    for (int y = 0; y < Height; y++) {
        auto& line = regs.lines[y];
        for (int i = 0; i < VideoRegs; i++) line[i] = le16(io, 2 * i);
        // line 0 gets what the frame started with, which the HBlank writers set up from the
        // same source: take their first values for it
        int src = std::max(0, y - 1);
        for (auto& d : dmas) d.apply(mem, src, line);
        for (auto [reg, value] : by_line[src])
            if (reg >= 0 && reg < 0x60) line[reg >> 1] = value;
    }
    return regs;
}

FieldReference FieldReference::capture(Memory& mem, int field_palettes) {
    FieldReference r;
    for (int bg = 0; bg < 4; bg++) {
        r.scroll[2 * bg] = mem.u16(Io + bg_hofs(bg));
        r.scroll[2 * bg + 1] = mem.u16(Io + bg_vofs(bg));
    }
    auto pal = mem.bytes(Palette, field_palettes * 32);
    r.palette.resize(field_palettes * 16);
    for (size_t i = 0; i < r.palette.size(); i++) r.palette[i] = le16(pal, 2 * i);
    auto oam = mem.bytes(Oam, 0x400);
    for (int i = 0; i < 128; i++) {
        int a0 = oam[8 * i] | oam[8 * i + 1] << 8, a2 = oam[8 * i + 4] | oam[8 * i + 5] << 8;
        if ((a0 & 0x300) != 0x200) r.obj_tiles.insert(a2 & 0x3FF);   // not hidden
    }
    return r;
}

FieldComposite compose(Memory& mem, const ScanlineRegisters& regs, const FieldReference& reference, int field_bgs,
                       int field_palettes) {
    constexpr Cells Screen{Width, Height};
    auto vram = mem.bytes(Vram, 0x18000);
    auto pal_raw = mem.bytes(Palette, 0x400);
    std::vector<uint16_t> pal(0x200);
    for (size_t i = 0; i < pal.size(); i++) pal[i] = le16(pal_raw, 2 * i);
    auto objs = sprite_layer(mem, vram, pal, reference, regs);

    FieldComposite out;
    out.field.assign(Screen.count() * 4, 0.0f);
    out.overlay.assign(Screen.count() * 4, 0);
    for (int y = 0; y < Height; y++) {
        const ScreenLine line(regs, reference, y, field_bgs);
        for (int x = 0; x < Width; x++) {
            const size_t i = Screen.at(x, y);
            if (line.blank()) game_pixel(out.overlay, i);
            else line.put(out, x, line.look(vram, pal, objs[i], x));
        }
    }
    out.field_fade = field_fade(pal.data(), pal.size(), reference, field_palettes);
    return out;
}

ScreenFade field_fade(const uint16_t* pal, size_t pal_len, const FieldReference& reference, int field_palettes) {
    // least squares in (a, a*kR, a*kG, a*kB): c - r = -a*r + a*k, per channel
    std::array<std::array<double, 5>, 4> m{};
    size_t n = std::min({static_cast<size_t>(std::max(field_palettes, 0)) * 16, reference.palette.size(), pal_len});
    for (size_t i = 0; i < n; i++) {
        int r = reference.palette[i], c = pal[i];
        for (int ch = 0; ch < 3; ch++) {
            double rv = (r >> (5 * ch)) & 31, cv = (c >> (5 * ch)) & 31;
            double row[4] = {-rv, 0, 0, 0};
            row[1 + ch] = 1;
            for (int p = 0; p < 4; p++) {
                for (int q = 0; q < 4; q++) m[p][q] += row[p] * row[q];
                m[p][4] += row[p] * (cv - rv);
            }
        }
    }
    auto sol = solve(m);
    if (!sol || (*sol)[0] < 0.02) return {};
    double a = std::min((*sol)[0], 1.0);
    auto K = [&](int ch) {
        return static_cast<uint8_t>(std::clamp((*sol)[1 + ch] / (*sol)[0] * 255 / 31, 0.0, 255.0));
    };
    return {static_cast<float>(a), K(0), K(1), K(2)};
}

}  // namespace emerald
