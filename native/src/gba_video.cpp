#include "gba_video.hpp"

#include <algorithm>
#include <climits>
#include <cmath>
#include <optional>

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

/// The sprites that aren't the field's (their tiles weren't on screen in the reference):
/// each screen pixel's colour from the frontmost one there, and its priority; (-1, 0) where
/// none is.
std::vector<ObjPixel> sprite_layer(Memory& mem, const std::vector<uint8_t>& vram, const std::vector<uint16_t>& pal,
                                   const FieldReference& ref, const ScanlineRegisters& regs) {
    std::vector<ObjPixel> out(Width * Height);
    auto oam = mem.bytes(Oam, 0x400);
    bool one_d = (regs.at(0, DISPCNT) & 0x40) != 0;
    auto A = [&](int i, int a) { return oam[8 * i + 2 * a] | oam[8 * i + 2 * a + 1] << 8; };
    // backwards, so the lower OAM index (in front) is drawn last
    for (int i = 127; i >= 0; i--) {
        int a0 = A(i, 0), a1 = A(i, 1), a2 = A(i, 2);
        bool affine = (a0 & 0x100) != 0;
        if (!affine && (a0 & 0x200) != 0) continue;   // hidden
        if (((a0 >> 10) & 3) == 2) continue;          // an OBJ window shape
        int shape = (a0 >> 14) & 3;
        if (shape == 3) continue;
        int tile = a2 & 0x3FF;
        if (ref.obj_tiles.contains(tile)) continue;
        auto [w, h] = ObjSizes[shape][(a1 >> 14) & 3];
        bool double_size = affine && (a0 & 0x200) != 0;
        int bw = double_size ? 2 * w : w, bh = double_size ? 2 * h : h;
        int sy0 = a0 & 0xFF, sx0 = a1 & 0x1FF;
        if (sy0 >= Height) sy0 -= 256;
        if (sx0 >= Width) sx0 -= 512;
        bool eight = (a0 & 0x2000) != 0;
        int prio = (a2 >> 10) & 3, pal_bank = (a2 >> 12) & 15;
        int16_t pa = 256, pb = 0, pc = 0, pd = 256;
        if (affine) {
            int m = (a1 >> 9) & 31;
            auto P = [&](int k) {
                return static_cast<int16_t>(oam[32 * m + 8 * k + 6] | oam[32 * m + 8 * k + 7] << 8);
            };
            pa = P(0);
            pb = P(1);
            pc = P(2);
            pd = P(3);
        }
        bool hflip = !affine && (a1 & 0x1000) != 0, vflip = !affine && (a1 & 0x2000) != 0;
        for (int yy = 0; yy < bh; yy++) {
            int sy = sy0 + yy;
            if (sy < 0 || sy >= Height) continue;
            for (int xx = 0; xx < bw; xx++) {
                int sx = sx0 + xx;
                if (sx < 0 || sx >= Width) continue;
                int tx, ty;
                if (affine) {
                    int cx = xx - bw / 2, cy = yy - bh / 2;
                    tx = ((pa * cx + pb * cy) >> 8) + w / 2;
                    ty = ((pc * cx + pd * cy) >> 8) + h / 2;
                    if (tx < 0 || ty < 0 || tx >= w || ty >= h) continue;
                } else {
                    tx = hflip ? w - 1 - xx : xx;
                    ty = vflip ? h - 1 - yy : yy;
                }
                int tiles_across = one_d ? w / 8 * (eight ? 2 : 1) : 32;
                int t = tile + (ty / 8) * tiles_across + (tx / 8) * (eight ? 2 : 1);
                if (eight) {
                    size_t at = 0x10000 + (t & 0x3FF) * 32 + (ty & 7) * 8 + (tx & 7);
                    if (at >= vram.size()) continue;
                    int idx = vram[at];
                    if (idx == 0) continue;
                    out[sy * Width + sx] = {pal[0x100 + idx], prio};
                } else {
                    size_t at = 0x10000 + (t & 0x3FF) * 32 + (ty & 7) * 4 + (tx & 7) / 2;
                    if (at >= vram.size()) continue;
                    int idx = (vram[at] >> ((tx & 1) * 4)) & 15;
                    if (idx == 0) continue;
                    out[sy * Width + sx] = {pal[0x100 + pal_bank * 16 + idx], prio};
                }
            }
        }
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

bool FieldComposite::field_visible() const {
    for (size_t i = 3; i < field.size(); i += 4)
        if (field[i] != 0) return true;
    return false;
}

FieldComposite compose(Memory& mem, const ScanlineRegisters& regs, const FieldReference& reference, int field_bgs,
                       int field_palettes) {
    constexpr int W = Width, H = Height;
    auto vram = mem.bytes(Vram, 0x18000);
    auto pal_raw = mem.bytes(Palette, 0x400);
    std::vector<uint16_t> pal(0x200);
    for (size_t i = 0; i < pal.size(); i++) pal[i] = le16(pal_raw, 2 * i);
    auto objs = sprite_layer(mem, vram, pal, reference, regs);

    FieldComposite out;
    out.field.assign(W * H * 4, 0.0f);
    out.overlay.assign(W * H * 4, 0);
    for (int y = 0; y < H; y++) {
        int dispcnt = regs.at(y, DISPCNT);
        bool forced_blank = (dispcnt & 0x80) != 0;
        int mosaic = regs.at(y, MOSAIC);
        int mos_w = (mosaic & 15) + 1, mos_h = ((mosaic >> 4) & 15) + 1;
        Window win0(regs.at(y, WIN0H), regs.at(y, WIN0V), y, (dispcnt & 0x2000) != 0);
        Window win1(regs.at(y, WIN1H), regs.at(y, WIN1V), y, (dispcnt & 0x4000) != 0);
        bool windows = (dispcnt & 0xE000) != 0;
        int win_in = regs.at(y, WININ), win_out = regs.at(y, WINOUT);
        int bldcnt = regs.at(y, BLDCNT), bld_mode = (bldcnt >> 6) & 3;
        int eva = std::min(regs.at(y, BLDALPHA) & 31, 16), evb = std::min((regs.at(y, BLDALPHA) >> 8) & 31, 16);
        int bldy = std::min(regs.at(y, BLDY) & 31, 16);
        // the field's top background, and where it's scrolled to against the reference
        int field_bg = -1, field_prio = 99;
        for (int bg = 0; bg < 4; bg++) {
            if ((field_bgs & (1 << bg)) == 0 || (dispcnt & (0x100 << bg)) == 0) continue;
            int p = regs.at(y, bg_cnt(bg)) & 3;
            if (p < field_prio) {
                field_bg = bg;
                field_prio = p;
            }
        }
        int bg0cnt = regs.at(y, BG0CNT);
        bool bg0 = (field_bgs & 1) == 0 && (dispcnt & 0x100) != 0;

        for (int x = 0; x < W; x++) {
            size_t i = static_cast<size_t>(y) * W + x;
            if (forced_blank) {
                game_pixel(out.overlay, i);
                continue;
            }
            int mask = !windows           ? 0x3F
                       : win0.contains(x) ? win_in & 0x3F
                       : win1.contains(x) ? (win_in >> 8) & 0x3F
                                          : win_out & 0x3F;   // (the OBJ window isn't modelled)
            // candidates: (sort key, layer bit, colour or -1 for the field)
            struct Cand {
                int key, layer, color;
            };
            Cand top{INT_MAX, Bd, pal[0]}, second = top;
            auto offer = [&](int key, int layer, int color) {
                if (key < top.key) {
                    second = top;
                    top = {key, layer, color};
                } else if (key < second.key) second = {key, layer, color};
            };
            if (field_bg >= 0 && (mask & (1 << field_bg)) != 0) offer(field_prio * 8 + 1 + field_bg, field_bg, -1);
            if (bg0 && (mask & 1) != 0)
                if (auto c0 = bg0_pixel(vram, pal, regs, y, x, bg0cnt, mos_w, mos_h))
                    offer((bg0cnt & 3) * 8 + 1, 0, *c0);
            if ((dispcnt & 0x1000) != 0 && (mask & (1 << Obj)) != 0 && objs[i].color >= 0)
                offer(objs[i].prio * 8, Obj, objs[i].color);

            bool effects = !windows || (mask & 0x20) != 0;
            bool t1_top = (bldcnt & (1 << top.layer)) != 0, t2_second = (bldcnt & (0x100 << second.layer)) != 0;
            if (top.color < 0) {
                // the field on top
                auto p = field_pos(regs, reference, y, x, field_bg, mos_w, mos_h);
                float bright = 0, weight = 1;
                if (effects && t1_top && bld_mode == 2) bright = bldy / 16.0f;
                else if (effects && t1_top && bld_mode == 3) bright = -bldy / 16.0f;
                else if (effects && t1_top && bld_mode == 1 && t2_second && second.color >= 0) {
                    weight = eva / 16.0f;
                    set_overlay(out.overlay, i, second.color, evb / 16.0f);
                }
                set_field(out.field, i, p.x, p.y, bright, p.flat ? -weight : weight);
            } else if (effects && bld_mode == 1 && t1_top && t2_second && second.color < 0 && second.key != INT_MAX) {
                // something blended over the field
                auto p = field_pos(regs, reference, y, x, field_bg, mos_w, mos_h);
                set_field(out.field, i, p.x, p.y, 0, (p.flat ? -1 : 1) * evb / 16.0f);
                set_overlay(out.overlay, i, top.color, eva / 16.0f);
            } else game_pixel(out.overlay, i);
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
