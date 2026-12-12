#include "characters.hpp"

using godot::Color;

namespace gba3d::characters {

namespace {

Color C(int rgb) { return Color(((rgb >> 16) & 0xFF) / 255.f, ((rgb >> 8) & 0xFF) / 255.f, (rgb & 0xFF) / 255.f); }

const Color Fair = C(0xEDBA99), Light = C(0xF2C2A0), Tan = C(0xD9A07A);

/// Brendan: white cap read as light hair, red top. The player and the rival.
const CharacterLook Brendan{"Casual2_Male",
                            {{"Skin", Fair}, {"Hair", C(0xE0E0DB)}, {"Shirt", C(0xC72921)}, {"Pants", C(0x292933)}, {"Belt", C(0x1F1F1F)}}};

/// May: brown hair, red top, blue shorts.
const CharacterLook May{"Casual_Female",
                        {{"Skin", Light}, {"Hair", C(0x734521)}, {"Shirt", C(0xD12629)}, {"Pants", C(0x3359BF)}, {"Belt", C(0xD9D9D9)}}};

/// Object graphics are shared across maps. Keep the same look when an NPC
/// moves or the player crosses a map boundary.
const std::map<std::string, CharacterLook>& by_gfx() {
    static const std::map<std::string, CharacterLook> looks{
        // the rival is the other protagonist, drawn with the same model as the player would be
        {"BRENDAN_NORMAL", Brendan},
        {"RIVAL_BRENDAN_NORMAL", Brendan},
        {"MAY_NORMAL", May},
        {"RIVAL_MAY_NORMAL", May},

        // the player's mom (house, bedroom, and outside on moving day): auburn hair, pink top
        {"MOM",
         {"Casual2_Female",
          {{"Skin", Light}, {"Hair", C(0x9C4A2E)}, {"Shirt", C(0xE88AA6)}, {"Pants", C(0x8C2E3B)}, {"Belt", C(0xF0F0F0)}},
          1.65f}},
        // the rival's mom (WOMAN_4): dark hair, green top
        {"WOMAN_4",
         {"Casual3_Female",
          {{"Skin", Light}, {"Hair", C(0x3B2A22)}, {"Shirt", C(0x4F9A5E)}, {"Pants", C(0xE6DFC8)}, {"Belt", C(0x6B4A2E)}},
          1.65f}},
        // Dad, when he is at home: dark hair, jacket over a red shirt
        {"NORMAN",
         {"Suit_Male",
          {{"Skin", Fair},
           {"Hair", C(0x1F1F24)},
           {"Black", C(0x6E5A3A)},
           {"Shirt", C(0xB8322B)},
           {"Belt", C(0x2A2A2A)},
           {"Details", C(0x2A2A2A)}},
          1.75f}},
        // the rival's little brother/sister in a ninja costume
        {"NINJA_BOY",
         {"Ninja_Male", {{"Skin", Light}, {"Main", C(0x2E3A4F)}, {"Details", C(0xC0392B)}, {"Grey", C(0x7A7F87)}}, 1.1f}},

        // Professor Birch: brown hair and beard, lab coat over a green shirt
        {"PROF_BIRCH",
         {"Doctor_Male_Old",
          {{"Skin", Tan}, {"Hair", C(0x5A3A22)}, {"Main", C(0xF2F2EE)}, {"Black", C(0x2F4F3A)}, {"Brown", C(0x6B4A2E)}},
          1.75f}},
        // his aide in the lab
        {"SCIENTIST_1",
         {"Doctor_Male_Young",
          {{"Skin", Fair}, {"Hair", C(0x2B2B30)}, {"Main", C(0xF2F2EE)}, {"Black", C(0x3A4A6B)}, {"Brown", C(0x4A3524)}},
          1.7f}},

        // Littleroot residents, including the girl at the Route 101 exit.
        {"TWIN", {"characters/generated/twin", {}, 1.05f}},
        {"FAT_MAN", {"characters/generated/fat_man", {}, 1.65f}},
        {"BOY_2", {"characters/generated/boy_2", {}, 1.15f}},

        // Oldale residents, Mart guide and the man looking for footprints.
        {"GIRL_3", {"characters/generated/girl_3", {}, 1.35f}},
        {"MART_EMPLOYEE", {"characters/generated/mart_employee", {}, 1.65f}},
        {"MANIAC", {"characters/generated/maniac", {}, 1.65f}},
    };
    return looks;
}

}  // namespace

const CharacterLook* for_gfx(const std::string& gfx) {
    auto it = by_gfx().find(gfx);
    return it != by_gfx().end() ? &it->second : nullptr;
}

const CharacterLook& for_player(int gender) { return gender == 1 ? May : Brendan; }

}  // namespace gba3d::characters
