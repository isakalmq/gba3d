// Decode Gen 3 encoded strings (charmap.txt).
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <unordered_map>

namespace emerald {

/// Decode until EOS (or `stop` bytes) into UTF-8. Paragraph breaks become a blank line,
/// scrolls and newlines a newline; formatting codes are dropped.
std::string decode_text(const uint8_t* data, size_t len, const std::unordered_map<int, std::string>& charmap,
                        size_t stop = SIZE_MAX);

}  // namespace emerald
