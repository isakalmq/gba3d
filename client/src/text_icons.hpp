// The bridge writes the game's keypad icons into its text as their names in braces
// ({A_BUTTON}, {DPAD_UPDOWN}); windows draw them as small button icons. No Godot here, so
// it can be tested on its own.
#pragma once

#include <string>
#include <vector>

namespace gba3d {

struct TextRun {
    std::string text;
    /// The run is a keypad icon: text is what goes on it ("A", "START"); dpad marks the
    /// direction pad, which has no label.
    bool icon = false, dpad = false;
};

/// Split a line into plain text and keypad icons. Braces that aren't an icon's name stay text.
inline std::vector<TextRun> text_runs(const std::string& line) {
    std::vector<TextRun> runs;
    auto add_text = [&](const std::string& s) {
        if (s.empty()) return;
        if (!runs.empty() && !runs.back().icon) runs.back().text += s;
        else runs.push_back({s});
    };
    size_t i = 0;
    while (i < line.size()) {
        size_t open = line.find('{', i);
        if (open == std::string::npos) break;
        size_t close = line.find('}', open);
        if (close == std::string::npos) break;
        std::string name = line.substr(open + 1, close - open - 1);
        bool button = name.size() > 7 && name.ends_with("_BUTTON");
        bool dpad = name.starts_with("DPAD_");
        add_text(line.substr(i, open - i + ((button || dpad) ? 0 : close + 1 - open)));
        if (button) runs.push_back({name.substr(0, name.size() - 7), true, false});
        else if (dpad) runs.push_back({"", true, true});
        i = close + 1;
    }
    add_text(line.substr(i));
    return runs;
}

}  // namespace gba3d
