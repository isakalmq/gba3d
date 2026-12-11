// Read access to the GBA bus, and what the host loop needs from an emulator. Nothing here
// knows which game runs.
#pragma once

#include <cstddef>
#include <cstdint>
#include <stdexcept>
#include <string>
#include <vector>

struct gh;

namespace emerald {

/// A read the memory can't serve: an address outside the regions it has, or past one's end.
struct MemoryError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

/// Read access to the GBA bus (only the regions the bridge needs). Little endian.
class Memory {
public:
    virtual ~Memory() = default;
    /// Copy n bytes at address into dst; false if they can't be read.
    virtual bool read(uint32_t address, void* dst, size_t n) = 0;

    void read_or_throw(uint32_t address, void* dst, size_t n);
    std::vector<uint8_t> bytes(uint32_t address, size_t n);
    uint8_t u8(uint32_t address);
    uint16_t u16(uint32_t address);
    uint32_t u32(uint32_t address);
    int16_t s16(uint32_t address) { return static_cast<int16_t>(u16(address)); }
};

/// What the host loop needs from an emulator, real or fake.
class Core : public Memory {
public:
    virtual void set_keys(uint32_t keys) = 0;
    virtual void run_frame() = 0;
    virtual uint32_t frame() = 0;
};

/// libmgba through gbahost: memory read straight from mGBA's own buffers. Doesn't own the
/// emulator.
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

/// Callbacks a host program supplies (the C# fake game, test memories).
struct CoreCallbacks {
    void* ctx = nullptr;
    /// 1 if the bytes were read, 0 if not
    int (*read)(void* ctx, uint32_t address, uint32_t n, uint8_t* dst) = nullptr;
    void (*set_keys)(void* ctx, uint32_t keys) = nullptr;
    void (*run_frame)(void* ctx) = nullptr;
    uint32_t (*frame)(void* ctx) = nullptr;
};

class CallbackCore final : public Core {
public:
    explicit CallbackCore(CoreCallbacks cb) : cb_(cb) {}
    bool read(uint32_t address, void* dst, size_t n) override;
    void set_keys(uint32_t keys) override;
    void run_frame() override;
    uint32_t frame() override;

private:
    CoreCallbacks cb_;
};

}  // namespace emerald
