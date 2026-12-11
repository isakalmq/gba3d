#include "intents.hpp"

#include <algorithm>
#include <cstdio>

using namespace emerald;

namespace gba3d::intents {

Intent interact(int local_id) {
    Intent it;
    it.kind = IntentKind::Interact;
    it.local_id = local_id;
    return it;
}

Intent interact_at(int x, int y) {
    Intent it;
    it.kind = IntentKind::Interact;
    it.x = x;
    it.y = y;
    return it;
}

Intent advance_text(bool until_closed) {
    Intent it;
    it.kind = IntentKind::AdvanceText;
    it.until_closed = until_closed;
    return it;
}

Intent choose(int index) {
    Intent it;
    it.kind = IntentKind::Choose;
    it.index = index;
    return it;
}

const char* dir_name(Dir d) {
    switch (d) {
        case Dir::South: return "South";
        case Dir::North: return "North";
        case Dir::West: return "West";
        case Dir::East: return "East";
        default: return "None";
    }
}

std::string describe(const Intent& it) {
    std::string id = "#" + std::to_string(it.id);
    std::string s;
    switch (it.kind) {
        case IntentKind::Face: s = id + " face " + dir_name(it.direction); break;
        case IntentKind::Interact:
            s = it.local_id ? id + " interact npc " + std::to_string(*it.local_id)
                            : id + " interact (" + std::to_string(it.x) + "," + std::to_string(it.y) + ")";
            break;
        case IntentKind::AdvanceText: s = id + " advance_text" + (it.until_closed ? " until_closed" : ""); break;
        case IntentKind::Choose: s = id + " choose " + std::to_string(it.index); break;
        default: {
            char hex[16];
            std::snprintf(hex, sizeof hex, "%x", it.buttons);
            s = id + " press " + hex + " x" + std::to_string(it.frames);
        }
    }
    if (it.finished()) s += std::string(" -> ") + (it.status == IntentStatus::Done ? "done" : "aborted") + " " + it.reason;
    return s;
}

std::string describe(const GameEvent& e) {
    std::string s = e.kind;
    // by key, as the C# client showed them (they came to it as a JSON object)
    auto data = e.data;
    std::stable_sort(data.begin(), data.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
    for (const auto& [key, value] : data) {
        s += " " + key + "=";
        if (auto* i = std::get_if<int>(&value)) s += std::to_string(*i);
        else if (auto* str = std::get_if<std::string>(&value)) s += *str;
        else s += dir_name(std::get<Dir>(value));
    }
    return s;
}

}  // namespace gba3d::intents
