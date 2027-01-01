// The client's command line (--key value, --key=value, --flag) and the small texts in its values.
#pragma once

#include <charconv>
#include <map>
#include <optional>
#include <string>
#include <utility>
#include <vector>

namespace gba3d {

inline std::vector<std::string> split(const std::string& s, char sep) {
    std::vector<std::string> out;
    size_t start = 0;
    for (size_t i; (i = s.find(sep, start)) != std::string::npos; start = i + 1)
        out.push_back(s.substr(start, i - start));
    out.push_back(s.substr(start));
    return out;
}

inline std::string trim(const std::string& s) {
    const size_t a = s.find_first_not_of(" \t"), b = s.find_last_not_of(" \t");
    return a == std::string::npos ? "" : s.substr(a, b - a + 1);
}

/// The parts of a list that aren't empty.
inline std::vector<std::string> items(const std::string& s, char sep) {
    std::vector<std::string> out;
    for (const auto& part : split(s, sep))
        if (!trim(part).empty()) out.push_back(trim(part));
    return out;
}

/// The whole text as a number, or nothing (std::from_chars: no exceptions, which the web build can't catch).
template <class T>
std::optional<T> parse_number(const std::string& s) {
    const std::string t = trim(s);
    T v{};
    const auto [end, ec] = std::from_chars(t.data(), t.data() + t.size(), v);
    return ec == std::errc() && end == t.data() + t.size() ? std::optional(v) : std::nullopt;
}

/// Numbers with commas between them: nothing if one isn't.
template <class T>
std::optional<std::vector<T>> parse_numbers(const std::string& s) {
    std::vector<T> out;
    if (s.empty()) return out;
    for (const auto& part : split(s, ',')) {
        const auto v = parse_number<T>(part);
        if (!v) return std::nullopt;
        out.push_back(*v);
    }
    return out;
}

struct CommandLine {
    std::map<std::string, std::string> options;
    std::string wrong;   // the first option whose value isn't what it should be

    explicit CommandLine(const std::vector<std::string>& argv) {
        for (size_t i = 0; i < argv.size(); i++) {
            if (!argv[i].starts_with("--")) continue;
            const std::string key = argv[i].substr(2);
            if (const auto eq = key.find('='); eq != std::string::npos) options[key.substr(0, eq)] = key.substr(eq + 1);
            else if (i + 1 < argv.size() && !argv[i + 1].starts_with("--")) options[key] = argv[++i];
            else options[key] = "";
        }
    }
    bool has(const std::string& key) const { return options.contains(key); }
    std::string text(const std::string& key) const {
        const auto it = options.find(key);
        return it == options.end() ? "" : it->second;
    }
    /// The numbers of an option, `count` of them; nothing if it isn't given.
    template <class T>
    std::optional<std::vector<T>> numbers(const std::string& key, size_t count) {
        if (!has(key)) return std::nullopt;
        auto v = parse_numbers<T>(text(key));
        if (v && v->size() == count) return v;
        if (wrong.empty()) wrong = key;
        return std::nullopt;
    }
    template <class T>
    std::optional<T> number(const std::string& key) {
        const auto v = numbers<T>(key, 1);
        return v ? std::optional(v->front()) : std::nullopt;
    }
};

}  // namespace gba3d
