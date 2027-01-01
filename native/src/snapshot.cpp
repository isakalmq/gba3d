#include "snapshot.hpp"

#include <string>

namespace emerald {

std::string menu_name(const MenuInfo& m) { return m.kind == MenuKind::Game ? m.id : name_of(m.kind); }

std::string TextInfo::text_box(const std::string& shown, bool waiting, int lines) {
    std::string s = shown;
    auto ends = [&](const char* t) {
        size_t n = std::char_traits<char>::length(t);
        return s.size() >= n && s.compare(s.size() - n, n, t) == 0;
    };
    if (waiting) {
        if (ends("\n\n")) s.resize(s.size() - 2);
        else if (ends("\n")) s.resize(s.size() - 1);
    }
    if (auto page = s.rfind("\n\n"); page != std::string::npos) s = s.substr(page + 2);
    std::vector<std::string> all;
    for (size_t start = 0;;) {
        size_t nl = s.find('\n', start);
        all.push_back(s.substr(start, nl == std::string::npos ? std::string::npos : nl - start));
        if (nl == std::string::npos) break;
        start = nl + 1;
    }
    size_t skip = lines >= static_cast<int>(all.size()) ? 0 : all.size() - std::max(lines, 0);
    std::string out;
    for (size_t i = skip; i < all.size(); i++) {
        if (i > skip) out += '\n';
        out += all[i];
    }
    return out;
}

}  // namespace emerald
