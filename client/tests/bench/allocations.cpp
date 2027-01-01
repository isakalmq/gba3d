// Only linked into the single-threaded map profiler. Count ordinary C++ allocations
// and requested bytes, excluding aligned allocations and mGBA's C allocator.
#include <cstddef>
#include <cstdlib>
#include <new>

namespace profile {
std::size_t calls = 0, bytes = 0;
}

void* operator new(std::size_t n) {
    ++profile::calls;
    profile::bytes += n;
    if (void* p = std::malloc(n ? n : 1)) return p;
    std::abort();
}

void operator delete(void* p) noexcept { std::free(p); }
void operator delete(void* p, std::size_t) noexcept { std::free(p); }
