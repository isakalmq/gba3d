// The C API over the C++ bridge. Every entry point catches what the C++ code throws and
// turns it into a NULL/0 result and a br_last_error() message.
#include "gba3d.h"

#include <cstdlib>
#include <cstring>
#include <exception>
#include <memory>
#include <string>
#include <string_view>

#include "data.hpp"
#include "text.hpp"

struct br_data {
    emerald::Data data;
};

namespace {

thread_local std::string last_error;

void fail(const char* what) { last_error = what ? what : "unknown error"; }

/// Run f, returning its result, or `failed` and setting the error if it throws.
template <class R, class F>
R guard(R failed, F&& f) {
    try {
        last_error.clear();
        return f();
    } catch (const std::exception& e) {
        fail(e.what());
    } catch (...) {
        fail("unknown error");
    }
    return failed;
}

char* dup(const std::string& s) {
    auto* p = static_cast<char*>(std::malloc(s.size() + 1));
    if (!p) throw std::bad_alloc();
    std::memcpy(p, s.c_str(), s.size() + 1);
    return p;
}

}  // namespace

extern "C" {

const char* br_last_error(void) { return last_error.c_str(); }

void br_free(void* p) { std::free(p); }

br_data* br_data_new(const char* json, size_t len) {
    return guard<br_data*>(nullptr, [&] {
        return new br_data{emerald::Data::parse(std::string_view(json, len))};
    });
}

void br_data_free(br_data* d) { delete d; }

char* br_text_decode(const br_data* d, const uint8_t* bytes, size_t len, int64_t stop) {
    return guard<char*>(nullptr, [&] {
        size_t s = stop < 0 ? SIZE_MAX : static_cast<size_t>(stop);
        return dup(emerald::decode_text(bytes, len, d->data.charmap, s));
    });
}

}  // extern "C"
