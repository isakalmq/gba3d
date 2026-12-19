#include "intents.hpp"

#include <algorithm>
#include <cstdio>

using namespace emerald;

namespace gba3d::intents {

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
    if (auto* f = std::get_if<intent::Face>(&it.args)) s = id + " face " + dir_name(f->direction);
    else if (auto* i = std::get_if<intent::Interact>(&it.args))
        s = i->local_id ? id + " interact npc " + std::to_string(*i->local_id)
                        : id + " interact (" + std::to_string(i->x) + "," + std::to_string(i->y) + ")";
    else if (auto* t = std::get_if<intent::AdvanceText>(&it.args))
        s = id + " advance_text" + (t->until_closed ? " until_closed" : "");
    else if (auto* c = std::get_if<intent::Choose>(&it.args)) s = id + " choose " + std::to_string(c->index);
    else if (auto* p = std::get_if<intent::Press>(&it.args)) {
        char hex[16];
        std::snprintf(hex, sizeof hex, "%x", p->buttons);
        s = id + " press " + hex + " x" + std::to_string(p->frames);
    }
    if (it.finished())
        s += std::string(" -> ") + (it.status == IntentStatus::Done ? "done" : "aborted") + " " + it.reason;
    return s;
}

std::string describe(const GameEvent& e) {
    std::string s = event_name(e.kind);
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
