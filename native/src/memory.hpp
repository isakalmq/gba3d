// Read access to the GBA bus, and what the host loop needs from an emulator. Nothing here
// knows which game runs.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

struct gh;

namespace emerald {

/// Read access to the GBA bus (only the regions the bridge needs). Little endian.
///
/// Nothing here throws (the web build can't catch an exception). A read the memory can't
/// serve, an address outside the regions it has or past one's end, gives zeros and is kept
/// as error() until clear_error(): a caller reads a whole snapshot, then checks once.
class Memory {
public:
    virtual ~Memory() = default;
    /// Copy n bytes at address into dst; false if they can't be read.
    virtual bool read(uint32_t address, void* dst, size_t n) = 0;

    /// The first read that failed since the last clear_error(), or empty.
    const std::string& error() const { return error_; }
    void clear_error() { error_.clear(); }

    std::vector<uint8_t> bytes(uint32_t address, size_t n);
    uint8_t u8(uint32_t address);
    uint16_t u16(uint32_t address);
    uint32_t u32(uint32_t address);
    int16_t s16(uint32_t address) { return static_cast<int16_t>(u16(address)); }

protected:
    /// Note a failure (the first one is kept).
    void fail(const std::string& what) {
        if (error_.empty()) error_ = what;
    }

private:
    /// read(), or zeros and a noted error.
    void read_checked(uint32_t address, void* dst, size_t n);

    std::string error_;
};

/// A cartridge image on its own, at the GBA's ROM address (0x08000000), with no emulator:
/// for reading a game's data offline (the map viewer's renders).
class RomImage final : public Memory {
public:
    explicit RomImage(std::vector<uint8_t> rom) : rom_(std::move(rom)) {}
    bool read(uint32_t address, void* dst, size_t n) override;

private:
    std::vector<uint8_t> rom_;
};

/// What the host loop needs from an emulator, real or fake.
class Core : public Memory {
public:
    virtual void set_keys(uint32_t keys) = 0;
    virtual void run_frame() = 0;
    virtual uint32_t frame() = 0;
};

/// libmgba through gbahost: memory read straight from mGBA's own buffers. Doesn't own the
/// emulator. If mGBA lacks a region the bridge needs, error() says so from the start.
class MgbaCore final : public Core {
public:
    explicit MgbaCore(::gh* h);
    bool read(uint32_t address, void* dst, size_t n) override;
    void set_keys(uint32_t keys) override;
    void run_frame() override;
    uint32_t frame() override;

private:
    struct Block {
        const uint8_t* ptr = nullptr;
        size_t size = 0;
        uint32_t start = 0;
    };
    Block map(const char* name);
    ::gh* h_;
    Block ewram_, iwram_, rom_, io_, palette_, vram_, oam_;
};

}  // namespace emerald
