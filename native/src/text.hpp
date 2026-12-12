// Decode Gen 3 encoded strings (charmap.txt).
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <unordered_map>

namespace emerald {

/// A game's text encoding, from its data (charmap.txt).
struct Charset {
    /// Single-byte characters.
    std::unordered_map<int, std::string> chars;
    /// Keypad icons (control code F8) by number, named as the game names them (A_BUTTON, DPAD_UPDOWN).
    std::unordered_map<int, std::string> keypad_icons;
};

/// Decode until EOS (or `stop` bytes) into UTF-8. Paragraph breaks become a blank line,
/// scrolls and newlines a newline; a keypad icon becomes its name in braces ({A_BUTTON}),
/// and other formatting codes are dropped.
std::string decode_text(const uint8_t* data, size_t len, const Charset& charset, size_t stop = SIZE_MAX);

}  // namespace emerald
