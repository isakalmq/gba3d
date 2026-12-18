#include "memory.hpp"

#include <cstdio>
#include <cstring>

extern "C" {
#include "gbahost.h"
}

namespace emerald {

static std::string hex8(uint32_t v) {
    char buf[16];
    std::snprintf(buf, sizeof buf, "%08x", v);
    return buf;
}

void Memory::read_checked(uint32_t address, void* dst, size_t n) {
    if (read(address, dst, n)) return;
    std::memset(dst, 0, n);
    fail("can't read " + std::to_string(n) + " bytes at " + hex8(address));
}

std::vector<uint8_t> Memory::bytes(uint32_t address, size_t n) {
    std::vector<uint8_t> out(n);
    if (n) read_checked(address, out.data(), n);
    return out;
}

uint8_t Memory::u8(uint32_t address) {
    uint8_t v;
    read_checked(address, &v, 1);
    return v;
}

uint16_t Memory::u16(uint32_t address) {
    uint8_t b[2];
    read_checked(address, b, 2);
    return static_cast<uint16_t>(b[0] | b[1] << 8);
}

uint32_t Memory::u32(uint32_t address) {
    uint8_t b[4];
    read_checked(address, b, 4);
    return static_cast<uint32_t>(b[0]) | static_cast<uint32_t>(b[1]) << 8 | static_cast<uint32_t>(b[2]) << 16 |
           static_cast<uint32_t>(b[3]) << 24;
}

// -- libmgba ----------------------------------------------------------------------------

MgbaCore::MgbaCore(::gh* h) : h_(h) {
    if (gh_color_bits() != 32) fail("libmgba must be built with 32-bit color");
    ewram_ = map("wram");
    iwram_ = map("iwram");
    rom_ = map("cart0");
    size_t io_size = 0;
    auto* io = static_cast<const uint8_t*>(gh_io(h_, &io_size));   // the I/O registers as last written
    if (io) io_ = {io, io_size, 0x04000000};
    else fail("I/O registers not available");
    palette_ = map("palette");
    vram_ = map("vram");
    oam_ = map("oam");
}

MgbaCore::Block MgbaCore::map(const char* name) {
    size_t size = 0;
    uint32_t start = 0;
    auto* p = static_cast<const uint8_t*>(gh_block(h_, name, &size, &start));
    if (!p || size == 0) {
        fail(std::string("memory block ") + name + " not available");
        return {};
    }
    return {p, size, start};
}

bool MgbaCore::read(uint32_t address, void* dst, size_t n) {
    const Block* b;
    switch (address >> 24) {
        case 0x02: b = &ewram_; break;
        case 0x03: b = &iwram_; break;
        case 0x04: b = &io_; break;
        case 0x05: b = &palette_; break;
        case 0x06: b = &vram_; break;
        case 0x07: b = &oam_; break;
        case 0x08:
        case 0x09:
        case 0x0A:
        case 0x0B:
        case 0x0C:
        case 0x0D: b = &rom_; break;
        default: return false;
    }
    if (!b->ptr) return false;
    size_t off = (address - b->start) % b->size;   // folds mirrors (ROM wait states, WRAM)
    if (off + n > b->size) return false;
    std::memcpy(dst, b->ptr + off, n);
    return true;
}

void MgbaCore::set_keys(uint32_t keys) { gh_set_keys(h_, keys); }
void MgbaCore::run_frame() { gh_run_frame(h_); }
uint32_t MgbaCore::frame() { return gh_frame(h_); }

bool RomImage::read(uint32_t address, void* dst, size_t n) {
    constexpr uint32_t Base = 0x08000000;
    if (address < Base || address - Base > rom_.size() || n > rom_.size() - (address - Base)) return false;
    std::memcpy(dst, rom_.data() + (address - Base), n);
    return true;
}

}  // namespace emerald
