#include "text.hpp"

#include <algorithm>

namespace emerald {

namespace {
constexpr uint8_t PromptScroll = 0xFA, PromptClear = 0xFB, ExtCtrl = 0xFC, Placeholder = 0xFD, Newline = 0xFE,
                  Eos = 0xFF;
constexpr uint8_t KeypadIcon = 0xF8, ExtraSymbol = 0xF9, Dynamic = 0xF7, ExtEscape = 0x0C;

// src/string_util.c GetExtCtrlCodeLength: code byte + its arguments
constexpr int ExtLen[] = {1, 2, 2, 2, 4, 2, 2, 1, 2, 1, 1, 3, 2, 2, 2, 1, 3, 2, 2, 2, 2, 1, 1, 1, 1};
constexpr size_t ExtLenCount = sizeof ExtLen / sizeof ExtLen[0];
}  // namespace

std::string decode_text(const uint8_t* data, size_t len, const Charset& charset, size_t stop) {
    const auto& charmap = charset.chars;
    std::string out;
    size_t n = std::min(stop, len);
    size_t i = 0;
    while (i < n) {
        uint8_t b = data[i];
        if (b == Eos) break;
        if (b == Newline || b == PromptScroll) out += '\n';
        else if (b == PromptClear) out += "\n\n";
        else if (b == ExtCtrl) {
            int code = i + 1 < len ? data[i + 1] : 0;
            if (code == ExtEscape && i + 2 < len) {
                auto it = charmap.find(data[i + 2]);
                if (it != charmap.end()) out += it->second;
            }
            i += 1 + (static_cast<size_t>(code) < ExtLenCount ? ExtLen[code] : 1);
            continue;
        } else if (b == KeypadIcon) {
            if (i + 1 < n)
                if (auto it = charset.keypad_icons.find(data[i + 1]); it != charset.keypad_icons.end())
                    out += "{" + it->second + "}";
            i += 2;
            continue;
        } else if (b == Placeholder || b == ExtraSymbol || b == Dynamic) {
            i += 2;
            continue;
        } else if (auto it = charmap.find(b); it != charmap.end()) out += it->second;
        i++;
    }
    return out;
}

}  // namespace emerald
