#include "snapshot.hpp"

#include <algorithm>
#include <cstdio>

#include "nlohmann/json.hpp"
#include "text.hpp"

namespace emerald {

namespace {

bool bit(int v, int n) { return ((v >> n) & 1) != 0; }
bool in_wram(uint32_t a) { return a >= 0x02000000 && a < 0x02040000; }

/// Main callbacks that run while a map loads, with the screen blacked out. After a warp:
/// CB2_LoadMap -> CB2_DoChangeMap -> CB2_LoadMap2 (the load itself, one long call that runs
/// over several frames) -> CB2_Overworld. Cave warps that change the Flash level go through
/// CB2_ChangeMapMain instead of straight to CB2_LoadMap2. Coming back from a full-screen menu
/// (bag, party...) or a battle, the field reloads in CB2_ReturnToFieldLocal
/// (CB2_ReturnToFieldLink when linked), reached through CB2_ReturnToField or, back to the
/// start menu, CB2_ReturnToFieldWithOpenMenu.
const char* const MapLoadCallbacks[] = {
    "CB2_LoadMap",       "CB2_DoChangeMap",        "CB2_LoadMap2",          "CB2_ChangeMapMain",
    "CB2_ReturnToField", "CB2_ReturnToFieldLocal", "CB2_ReturnToFieldLink", "CB2_ReturnToFieldWithOpenMenu",
};

std::string decode(Memory& mem, const Data& d, uint32_t addr, size_t n, size_t stop = SIZE_MAX) {
    auto raw = mem.bytes(addr, n);
    return decode_text(raw.data(), raw.size(), d.charmap, stop);
}

/// An object event. Jumping: its movement action is a two-tile jump (down a ledge) still
/// under way. The game moves such an object's coordinates one tile when the jump starts and
/// the second tile halfway through (InitJump, UpdateJumpAnim), so a view can't tell a jump
/// from two steps by the coordinates alone.
std::optional<ObjectInfo> read_object(Memory& mem, const Data& d, int slot) {
    uint32_t b = d.symbol("gObjectEvents") + static_cast<uint32_t>(slot * G::ObjectEventSize);
    int b0 = mem.u8(b);
    if ((b0 & 1) == 0) return std::nullopt;
    int b1 = mem.u8(b + 1), b2 = mem.u8(b + 2);
    int dirs = mem.u16(b + 0x18);
    int gfx = mem.u8(b + 5);
    bool held_active = bit(b0, 6), held_finished = bit(b0, 7), single_active = bit(b0, 1);
    auto gn = d.gfx_names.find(gfx);
    ObjectInfo o;
    o.slot = slot;
    o.local_id = mem.u8(b + 8);
    o.gfx_id = gfx;
    o.gfx = gn != d.gfx_names.end() ? gn->second : std::to_string(gfx);
    o.x = mem.s16(b + 0x10) - G::MapOffset;
    o.y = mem.s16(b + 0x12) - G::MapOffset;
    o.prev_x = mem.s16(b + 0x14) - G::MapOffset;
    o.prev_y = mem.s16(b + 0x16) - G::MapOffset;
    o.elevation = mem.u8(b + 0xB) & 0xF;
    o.facing = G::dir_from_byte(dirs & 0xF);
    o.movement_dir = G::dir_from_byte((dirs >> 4) & 0xF);
    o.movement_type = mem.u8(b + 6);
    o.trainer_type = mem.u8(b + 7);
    o.moving = (held_active && !held_finished) || single_active;
    o.invisible = bit(b1, 5);
    o.offscreen = bit(b1, 6);
    o.is_player = bit(b2, 0);
    int action = mem.u8(b + 0x1C);
    o.jumping = held_active && !held_finished && d.ledge_jumps.contains(action);
    if (auto f = d.step_frames.find(action); held_active && !held_finished && f != d.step_frames.end()) o.step_frames = f->second;
    return o;
}

std::vector<uint32_t> active_tasks(Memory& mem, const Data& d) {
    std::vector<uint32_t> out;
    uint32_t tasks = d.symbol("gTasks");
    for (int i = 0; i < G::NumTasks; i++) {
        uint32_t b = tasks + static_cast<uint32_t>(i * G::TaskSize);
        if (mem.u8(b + 4) != 0) out.push_back(mem.u32(b) & ~1u);
    }
    return out;
}

/// data[index] of the first active task running func, or nothing if none is running.
std::optional<int> task_data(Memory& mem, const Data& d, uint32_t func, int index) {
    uint32_t tasks = d.symbol("gTasks");
    for (int i = 0; i < G::NumTasks; i++) {
        uint32_t b = tasks + static_cast<uint32_t>(i * G::TaskSize);
        if (mem.u8(b + 4) != 0 && (mem.u32(b) & ~1u) == func) return mem.s16(b + G::TaskData + static_cast<uint32_t>(index * 2));
    }
    return std::nullopt;
}

/// data[0] of the first active task running func (by convention the task's step), or -1.
int task_step(Memory& mem, const Data& d, uint32_t func) { return task_data(mem, d, func, 0).value_or(-1); }

/// The field message, while its box is on screen. sFieldMessageBoxMode says a message is
/// printing, but the game sets it back to hidden as soon as the text is out (that's what
/// waitmessage waits for), while the box stays up until the script closes it, often after
/// waiting for A; so the box counts as open while its frame is drawn.
std::optional<TextInfo> read_printer_text(Memory& mem, const Data& d, uint32_t buf, size_t size, int window);

std::optional<TextInfo> read_text(Memory& mem, const Data& d) {
    if (mem.u8(d.symbol("sFieldMessageBoxMode")) == 0 && !dialogue_frame_shown(mem, d)) return std::nullopt;
    // field messages print gStringVar4 in window 0
    return read_printer_text(mem, d, d.symbol("gStringVar4"), 0x3E8, 0);
}

/// The text in buf as the window's text printer (struct TextPrinter, 0x24 bytes each in
/// sTextPrinters: the current character at +0, active at +0x1B, the render state at +0x1C) has
/// printed it so far.
std::optional<TextInfo> read_printer_text(Memory& mem, const Data& d, uint32_t buf, size_t size, int window) {
    auto raw = mem.bytes(buf, size);
    uint32_t printer = d.symbol("sTextPrinters") + static_cast<uint32_t>(window * 0x24);
    bool active = mem.u8(printer + 0x1B) != 0;
    int state = mem.u8(printer + 0x1C);
    uint32_t cur = mem.u32(printer);
    TextInfo t;
    t.full = decode_text(raw.data(), raw.size(), d.charmap);
    t.shown = active && cur >= buf && cur < buf + raw.size() ? decode_text(raw.data(), raw.size(), d.charmap, cur - buf)
                                                             : t.full;
    t.printing = active;
    // RENDER_STATE_WAIT (1, a wait-for-button code), RENDER_STATE_CLEAR (2, after a page
    // prompt) and RENDER_STATE_SCROLL_START (3, after a scroll prompt) all wait for A/B
    t.waiting = active && (state == 1 || state == 2 || state == 3);
    return t;
}

/// A call on the PokéNav (src/match_call.c): ExecuteMatchCall slides its window up from the
/// bottom (step 3), prints "………………" and a page prompt (step 4), then the caller's message
/// from gStringVar4 (step 5), waits for A or B, and slides the window away (steps 6-7). Both
/// print in the window tWindowId (data[2]), so with its own text printer.
std::optional<TextInfo> read_match_call(Memory& mem, const Data& d) {
    constexpr int SlideIn = 3, PrintMessage = 5;   // PrintIntro (4) between them
    uint32_t task = d.symbol("ExecuteMatchCall");
    int step = task_data(mem, d, task, 0).value_or(-1);
    if (step < SlideIn || step > PrintMessage) return std::nullopt;
    int window = task_data(mem, d, task, 2).value_or(0);
    if (window < 0 || window >= 32) return std::nullopt;
    std::optional<TextInfo> t =
        step == PrintMessage ? read_printer_text(mem, d, d.symbol("gStringVar4"), 0x3E8, window)
                             : read_printer_text(mem, d, d.symbol("sText_PokenavCallEllipsis"), d.sym_size("sText_PokenavCallEllipsis"), window);
    if (t) {
        t->kind = "call";
        if (step == SlideIn) t->shown.clear();   // readied, not printed yet
    }
    return t;
}

std::string replace_all(std::string s, const std::string& from, const std::string& to) {
    for (size_t at = s.find(from); at != std::string::npos; at = s.find(from, at + to.size())) s.replace(at, from.size(), to);
    return s;
}

/// The start menu's items (sCurrentStartMenuActions, sNumStartMenuActions action ids,
/// labelled from the data) and its cursor (sStartMenuCursorPos).
MenuInfo read_start_menu(Memory& mem, const Data& d, uint32_t sb2) {
    int n = std::min<int>(mem.u8(d.symbol("sNumStartMenuActions")), 9);
    auto actions = mem.bytes(d.symbol("sCurrentStartMenuActions"), n);
    std::string name = in_wram(sb2) ? decode(mem, d, sb2 + d.constant("SAVEBLOCK2_PLAYER_NAME"), 8) : "";
    MenuInfo m{"start", mem.u8(d.symbol("sStartMenuCursorPos")), 0, std::max(0, n - 1), {}};
    for (uint8_t a : actions)
        m.items.push_back(a < d.start_menu_actions.size() ? replace_all(d.start_menu_actions[a], "{PLAYER}", name)
                                                          : "#" + std::to_string(a));
    return m;
}

bool flag(Memory& mem, const Data& d, uint32_t sb1, int f) {
    return bit(mem.u8(sb1 + d.constant("SAVEBLOCK1_FLAGS") + static_cast<uint32_t>(f >> 3)), f & 7);
}

/// The save dialog's info window, as ShowSaveInfoWindow and BufferSaveMenuText fill it: the
/// map's region map section name (GetMapNameGeneric), the player's name, the badge flags set,
/// the Pokédex's caught count once the player has one, and the play time.
SaveInfo read_save_info(Memory& mem, const Data& d, uint32_t sb1, uint32_t sb2) {
    auto C = [&](const char* n) { return d.constant(n); };
    auto L = [&](const char* n) { return d.save_info_labels.at(n); };
    SaveInfo info;
    int sec = mem.u8(d.symbol("gMapHeader") + C("MAPHEADER_REGION_MAP_SECTION"));
    info.location = static_cast<size_t>(sec) < d.map_sections.size() ? d.map_sections[sec] : "";
    info.rows.push_back({L("player"), decode(mem, d, sb2 + C("SAVEBLOCK2_PLAYER_NAME"), 8)});
    int badges = 0;
    for (int f = C("FLAG_BADGE01_GET"), end = f + C("NUM_BADGES"); f < end; f++) badges += flag(mem, d, sb1, f);
    info.rows.push_back({L("badges"), std::to_string(badges)});
    if (flag(mem, d, sb1, C("FLAG_SYS_POKEDEX_GET"))) {
        // GetSetPokedexFlag(FLAG_GET_CAUGHT): the owned bit, which counts only while all three
        // copies of the seen bit agree with it
        uint32_t dex = sb2 + C("SAVEBLOCK2_POKEDEX");
        int n = C("NUM_DEX_FLAG_BYTES");
        auto owned = mem.bytes(dex + 0x10, n);
        auto seen = mem.bytes(dex + 0x44, n);
        auto seen1 = mem.bytes(sb1 + C("SAVEBLOCK1_SEEN1"), n);
        auto seen2 = mem.bytes(sb1 + C("SAVEBLOCK1_SEEN2"), n);
        auto caught = [&](int national) {
            size_t i = (national - 1) >> 3;
            int m = 1 << ((national - 1) & 7);
            if (i >= owned.size()) return false;
            return (owned[i] & m) && (seen[i] & m) && (seen1[i] & m) && (seen2[i] & m);
        };
        int nat_var = C("VAR_NATIONAL_DEX") - 0x4000;
        bool national = mem.u8(dex + 2) == C("NATIONAL_DEX_MAGIC") &&
                        mem.u16(sb1 + C("SAVEBLOCK1_VARS") + static_cast<uint32_t>(nat_var * 2)) == C("NATIONAL_DEX_VAR_VALUE") &&
                        flag(mem, d, sb1, C("FLAG_SYS_NATIONAL_DEX"));
        int count = 0;
        if (national)
            for (int s = 1; s <= C("NATIONAL_DEX_COUNT"); s++) count += caught(s);
        else
            for (int s : d.regional_dex) count += caught(s);
        info.rows.push_back({L("pokedex"), std::to_string(count)});
    }
    int hours = mem.u16(sb2 + C("SAVEBLOCK2_PLAY_TIME_HOURS")), minutes = mem.u8(sb2 + C("SAVEBLOCK2_PLAY_TIME_MINUTES"));
    char time[32];
    std::snprintf(time, sizeof time, "%d:%02d", hours, minutes);
    info.rows.push_back({L("time"), time});
    info.gender = mem.u8(sb2 + C("SAVEBLOCK2_PLAYER_GENDER"));
    return info;
}

/// Walking across a connection loads the next map in the middle of the overworld loop
/// (CameraMove -> LoadMapFromCameraTransition) and moves every object by the same amount;
/// gCamera (struct Camera: active:1, s32 x at +4, s32 y at +8) holds old minus new. Only a map
/// change between two loaded snapshots is a connection: a warp always goes through the
/// map-load callbacks, and gCamera.active stays set until the player next moves a tile.
std::optional<MapShift> read_map_shift(Memory& mem, const Data& d, const Snapshot* prev, bool loaded, int group, int num) {
    if (!prev || !prev->map_loaded || !loaded || (prev->map_group == group && prev->map_num == num)) return std::nullopt;
    uint32_t cam = d.symbol("gCamera");
    if ((mem.u8(cam) & 1) == 0) return std::nullopt;
    return MapShift{static_cast<int32_t>(0u - mem.u32(cam + 4)), static_cast<int32_t>(0u - mem.u32(cam + 8))};
}

uint8_t channel(int v) { return static_cast<uint8_t>(v * 255 / 31); }

/// The screen fade from gPaletteFade (struct PaletteFadeControl: u32 selected palettes; at +4
/// a u16 of delayCounter:6, y:5, targetY:5; at +6 blendColor:15, active:1; at +8 mode in bits
/// 8-9). A normal fade blends the selected palettes y/16 of the way to blendColor. A fade of
/// the whole screen selects every background palette; when it reaches its target the game
/// clears the selection but leaves the palettes at y until the next fade, so an empty
/// selection still counts. While a map loads the screen is blank.
ScreenFade read_fade(Memory& mem, const Data& d, bool loaded, bool loading_map, const Snapshot* prev) {
    if (loading_map) {
        if (prev && prev->fade.amount > 0) {
            ScreenFade f = prev->fade;
            f.amount = 1;
            return f;
        }
        return {1, 0, 0, 0};
    }
    if (!loaded) return {};   // battles and menus: the client shows the GBA screen
    uint32_t a = d.symbol("gPaletteFade");
    uint32_t selected = mem.u32(a);
    int y = (mem.u16(a + 4) >> 6) & 31, color = mem.u16(a + 6) & 0x7FFF, mode = (mem.u16(a + 8) >> 8) & 3;
    if (mode != 0 || y == 0 || (selected != 0 && (selected & 0xFFFF) != 0xFFFF)) return {};
    return {std::min(y, 16) / 16.0f, channel(color & 31), channel((color >> 5) & 31), channel((color >> 10) & 31)};
}

/// What the battle transitions' HBlank handlers (gMain.hblankCallback, src/battle_transition.c)
/// write after each line: BG1-3's horizontal (Swirl, Slice) or vertical (Shuffle, Ripple)
/// scroll, BLDY (WhiteBarsFade) or BG0's vertical scroll (FrontierLogoWave) from
/// gScanlineEffectRegBuffers[1][VCOUNT]; BG0's horizontal scroll from sTransitionData's
/// BG0HOFS_Lower (+0x18) above the middle line and BG0HOFS_Upper (+0x1A) below (Mugshots). The
/// rest of their work goes through HBlank DMA, which the video model reads itself.
std::vector<HBlankWrite> hblank_writes(Memory& mem, const Data& d) {
    std::vector<HBlankWrite> out;
    uint32_t cb = mem.u32(d.symbol("gMain") + 0x10) & ~1u;
    if (cb == 0) return out;
    uint32_t buf = d.symbol("gScanlineEffectRegBuffers") + 0x3C0 * 2;   // [1]
    auto all = [&](std::initializer_list<int> regs) {
        for (int line = 0; line < gba::Height - 1; line++) {
            uint16_t v = mem.u16(buf + static_cast<uint32_t>(2 * line));
            for (int r : regs) out.push_back({line, r, v});
        }
    };
    using namespace gba;
    if (cb == d.symbol("HBlankCB_Swirl") || cb == d.symbol("HBlankCB_Slice")) all({bg_hofs(1), bg_hofs(2), bg_hofs(3)});
    else if (cb == d.symbol("HBlankCB_Shuffle") || cb == d.symbol("HBlankCB_Ripple")) all({bg_vofs(1), bg_vofs(2), bg_vofs(3)});
    else if (cb == d.symbol("HBlankCB_WhiteBarsFade")) all({BLDY});
    else if (cb == d.symbol("HBlankCB_FrontierLogoWave")) all({BG0VOFS});
    else if (cb == d.symbol("HBlankCB_Mugshots")) {
        uint32_t td = mem.u32(d.symbol("sTransitionData"));
        if (!in_wram(td)) return out;
        uint16_t lower = mem.u16(td + 0x18), upper = mem.u16(td + 0x1A);
        for (int line = 0; line < Height - 1; line++) out.push_back({line, BG0HOFS, line < Height / 2 ? lower : upper});
    }
    return out;
}

/// The grey flashes that open a battle's transition: Task_BattleTransition_Intro blends every
/// palette tBlend/16 (data[7]) of the way to RGB(11, 11, 11) with BlendPalettes, not through
/// gPaletteFade.
ScreenFade read_battle_intro_fade(Memory& mem, const Data& d) {
    int blend = task_data(mem, d, d.symbol("Task_BattleTransition_Intro"), 7).value_or(0);
    if (blend <= 0) return {};
    return {std::min(blend, 16) / 16.0f, channel(11), channel(11), channel(11)};
}

/// The map name pop-up (src/map_name_popup.c). Task_MapNamePopUpWindow waits 30 frames, prints
/// the name (GetMapName of gMapHeader.regionMapSectionId) and slides the window down from 40
/// pixels above the screen (tYOffset, data[2]), 2 pixels a frame, holds it, and slides it back
/// up. A map entered while one shows hurries it out, then shows the new one. The window keeps
/// the name it was printed with, so a pop-up still on screen keeps the name it had.
std::optional<MapPopup> read_map_popup(Memory& mem, const Data& d, const Snapshot* prev) {
    constexpr int SlideIn = 0, Wait = 1, SlideOut = 2, Offscreen = 40;
    uint32_t func = d.symbol("Task_MapNamePopUpWindow");
    auto state = task_data(mem, d, func, 0);
    if (!state || (*state != SlideIn && *state != Wait && *state != SlideOut)) return std::nullopt;
    int y = std::clamp<int>(task_data(mem, d, func, 2).value_or(Offscreen), 0, Offscreen);
    MapPopup p;
    if (prev && prev->map_popup) {
        p = *prev->map_popup;
    } else {
        size_t sec = mem.u8(d.symbol("gMapHeader") + d.constant("MAPHEADER_REGION_MAP_SECTION"));
        p.name = sec < d.map_sections.size() ? d.map_sections[sec] : "";
        p.theme = sec < d.map_popup_themes.size() ? d.map_popup_themes[sec] : "";
    }
    p.shown = 1.f - static_cast<float>(y) / Offscreen;
    return p;
}

/// A field move's banner (FldEff_FieldMoveShowMon, src/field_effect.c). Outdoors,
/// Task_FieldMoveShowMonOutdoors grows window 0 from the right edge into the band between a
/// quarter and three quarters of the screen's height, then closes it to the middle; the
/// window is the banner (WIN0H/WIN0V as the game last wrote them: left and right, top and
/// bottom, a byte each). Indoors the banner slides across that band on BG0, so the band is
/// the whole of it. The Pokémon is a sprite (data[15]) holding its species in data[0].
std::optional<FieldMoveBanner> read_field_move_banner(Memory& mem, const Data& d) {
    constexpr uint32_t Win0H = 0x04000040, Win0V = 0x04000044, SpriteSize = 0x44, SpriteData = 0x2E;
    constexpr int Width = 240, Height = 160, MonSprite = 15, MaxSprites = 64;
    uint32_t outdoors = d.symbol("Task_FieldMoveShowMonOutdoors"), indoors = d.symbol("Task_FieldMoveShowMonIndoors");
    auto mon = task_data(mem, d, outdoors, MonSprite);
    bool inside = !mon;
    if (inside) mon = task_data(mem, d, indoors, MonSprite);
    if (!mon) return std::nullopt;
    FieldMoveBanner b;
    if (inside) b = {0, Height / 4, Width, Height - Height / 4};
    else {
        // the window is the banner from CreateBanner to ShrinkBanner (steps 2 to 4); before,
        // it still has whatever the field last set, and after, it is opened to the whole screen
        constexpr int CreateBanner = 2, ShrinkBanner = 4;
        int step = task_data(mem, d, outdoors, 0).value_or(-1);
        if (step < CreateBanner || step > ShrinkBanner) return std::nullopt;
        uint16_t h = mem.u16(Win0H), v = mem.u16(Win0V);
        b.left = std::min(h >> 8, Width), b.right = std::min(h & 0xFF, Width);
        b.top = std::min(v >> 8, Height), b.bottom = std::min(v & 0xFF, Height);
        if (b.right <= b.left || b.bottom <= b.top) return std::nullopt;   // not drawn yet, or closed
    }
    if (*mon >= 0 && *mon < MaxSprites)
        b.species = mem.u16(d.symbol("gSprites") + static_cast<uint32_t>(*mon) * SpriteSize + SpriteData);
    return b;
}

/// Fly (src/field_effect.c): Task_FlyOut runs its steps (tState, data[0]) before the warp,
/// Task_FlyIn after it. The bird is a sprite (gSprites[tBirdSpriteId], data[1]) from the step
/// that lets it out of its ball (out: after bird_leave_ball) to the one that destroys it (in:
/// wait_bird_return), positioned on the screen (x + x2, y + y2: struct Sprite at +0x20). While
/// it swoops with the player on it, SpriteCB_FlyBirdSwoopDown's sPlayerSpriteId (data[6]) is the
/// player's sprite rather than MAX_SPRITES.
std::optional<Fly> read_fly(Memory& mem, const Data& d) {
    constexpr uint32_t SpriteSize = 0x44, SpriteCallback = 0x1C, SpriteX = 0x20, SpriteData = 0x2E, SpriteFlags = 0x3E;
    constexpr int MaxSprites = 64;
    uint32_t out = d.symbol("Task_FlyOut"), in = d.symbol("Task_FlyIn");
    auto step = task_data(mem, d, out, 0);
    bool landing = !step;
    if (landing) step = task_data(mem, d, in, 0);
    if (!step) return std::nullopt;
    const auto& names = landing ? d.fly_in_steps : d.fly_out_steps;
    Fly f;
    f.phase = landing ? "in" : "out";
    f.step = *step >= 0 && static_cast<size_t>(*step) < names.size() ? names[static_cast<size_t>(*step)] : "";
    int bird = task_data(mem, d, landing ? in : out, 1).value_or(-1);
    // the bird is made as the step that creates it ends, and destroyed as the one that waits
    // for it to go back in its ball ends
    auto index = [&](const char* name) { return static_cast<int>(std::find(names.begin(), names.end(), name) - names.begin()); };
    bool exists = landing ? *step > index("bird_swoop_down") && *step <= index("wait_bird_return")
                          : *step > index("bird_leave_ball");
    if (exists && bird >= 0 && bird < MaxSprites) {
        uint32_t sp = d.symbol("gSprites") + static_cast<uint32_t>(bird) * SpriteSize;
        uint8_t flags = mem.u8(sp + SpriteFlags);
        bool in_use = flags & 1, invisible = flags & 4;
        if (in_use && !invisible) {
            f.bird = true;
            f.bird_x = static_cast<float>(mem.s16(sp + SpriteX) + mem.s16(sp + SpriteX + 4) - d.constant("PLAYER_SCREEN_X")) / 16.f;
            f.bird_y = static_cast<float>(mem.s16(sp + SpriteX + 2) + mem.s16(sp + SpriteX + 6) - d.constant("PLAYER_SCREEN_Y")) / 16.f;
            f.rider = (mem.u32(sp + SpriteCallback) & ~1u) == d.symbol("SpriteCB_FlyBirdSwoopDown") &&
                      mem.s16(sp + SpriteData + 6 * 2) != MaxSprites;
        }
    }
    return f;
}

MenuInfo read_menu(Memory& mem, const Data& d, const char* kind, bool yes_no_items) {
    uint32_t m = d.symbol("sMenu");
    MenuInfo info{kind, static_cast<int8_t>(mem.u8(m + 2)), static_cast<int8_t>(mem.u8(m + 3)),
                  static_cast<int8_t>(mem.u8(m + 4)), {}};
    if (yes_no_items) info.items = d.yes_no;
    return info;
}

/// The player's name as the game stores it (up to 7 characters and EOS).
std::vector<uint8_t> player_name_bytes(Memory& mem, const Data& d) {
    uint32_t sb2 = mem.u32(d.symbol("gSaveBlock2Ptr"));
    if (!in_wram(sb2)) return {};
    auto name = mem.bytes(sb2 + d.constant("SAVEBLOCK2_PLAYER_NAME"), 8);
    name.erase(std::find(name.begin(), name.end(), 0xFF), name.end());
    return name;
}

/// A string in the ROM (a menu label or description), with {PLAYER} put in as the game's
/// StringExpandPlaceholders does.
std::string rom_text(Memory& mem, const Data& d, uint32_t addr) {
    if (addr < 0x08000000 || addr >= 0x0A000000) return "";
    constexpr uint8_t Placeholder = 0xFD, PlaceholderPlayer = 0x01;
    auto raw = mem.bytes(addr, 256);
    std::vector<uint8_t> text;
    for (size_t i = 0; i < raw.size() && raw[i] != 0xFF; i++) {
        if (raw[i] == Placeholder && i + 1 < raw.size() && raw[i + 1] == PlaceholderPlayer) {
            auto name = player_name_bytes(mem, d);
            text.insert(text.end(), name.begin(), name.end());
            i++;
        } else text.push_back(raw[i]);
    }
    return decode_text(text.data(), text.size(), d.charmap);
}

/// The labels of `count` MenuActions (8 bytes each: the label's address, the callback) in a
/// table at `table`, or of the entries `order` lists (u8 indices) when it is given. Tables of
/// another stride (a label and a description) pass it.
std::vector<std::string> menu_labels(Memory& mem, const Data& d, uint32_t table, int count, uint32_t order = 0, int stride = 8) {
    std::vector<std::string> out;
    for (int i = 0; i < std::clamp(count, 0, 16); i++) {
        int entry = order ? mem.u8(order + static_cast<uint32_t>(i)) : i;
        out.push_back(rom_text(mem, d, mem.u32(table + static_cast<uint32_t>(entry * stride))));
    }
    return out;
}

/// The window's inside, in tiles (gWindows[id].window: bg, tilemapLeft, tilemapTop, width, height).
void read_window(Memory& mem, const Data& d, int window_id, MenuInfo& m) {
    if (window_id < 0 || window_id >= 32) return;
    uint32_t w = d.symbol("gWindows") + static_cast<uint32_t>(window_id * 12);
    if (mem.u8(w) == 0xFF) return;   // DUMMY_WIN_TEMPLATE: no window there
    m.left = mem.u8(w + 1);
    m.top = mem.u8(w + 2);
    m.width = mem.u8(w + 3);
    m.height = mem.u8(w + 4);
}

/// A script's multichoice (src/script_menu.c): the list is sMultichoiceLists[tMultichoiceId]
/// (data[7]; struct MultichoiceListStruct: the MenuActions' address, then their count) in the
/// window tWindowId (data[6]). The PC's list is filled by CreatePCMultichoice instead: the box
/// owner's PC (Lanette's once the player has met her), the player's PC, the Hall of Fame once
/// the game is clear, and LOG OFF. It writes the player's PC's name into gStringVar4 to print it,
/// so the message box's question, which came from there, is no longer in it: `message` gets
/// the question (EventScript_PCMainMenu's gText_WhichPCShouldBeAccessed) instead.
MenuInfo read_multichoice(Memory& mem, const Data& d, uint32_t sb1, std::string& message) {
    uint32_t task = d.symbol("Task_HandleMultichoiceInput");
    MenuInfo m = read_menu(mem, d, "multichoice", false);
    int id = task_data(mem, d, task, 7).value_or(-1);
    if (id == d.constant("MULTI_PC")) {
        uint32_t names = d.symbol("sPCNameStrings");   // SOMEONE'S, LANETTE'S, {PLAYER}'s, LOG OFF
        auto name = [&](int i) { return rom_text(mem, d, mem.u32(names + static_cast<uint32_t>(4 * i))); };
        bool lanette = in_wram(sb1) && flag(mem, d, sb1, d.constant("FLAG_SYS_PC_LANETTE"));
        m.items = {name(lanette ? 1 : 0), name(2)};
        if (in_wram(sb1) && flag(mem, d, sb1, d.constant("FLAG_SYS_GAME_CLEAR")))
            m.items.push_back(rom_text(mem, d, d.symbol("gText_HallOfFame")));
        m.items.push_back(name(3));
        message = rom_text(mem, d, d.symbol("gText_WhichPCShouldBeAccessed"));
    } else if (id >= 0 && static_cast<uint32_t>(id) * 8 < d.sym_size("sMultichoiceLists")) {
        uint32_t list = d.symbol("sMultichoiceLists") + static_cast<uint32_t>(id * 8);
        m.items = menu_labels(mem, d, mem.u32(list), mem.u8(list + 4));
    }
    read_window(mem, d, task_data(mem, d, task, 6).value_or(-1), m);
    return m;
}

/// The Pokémon Storage System's menu (Task_PCMainMenu, src/pokemon_storage_system.c), from its
/// input step (STATE_HANDLE_INPUT, 2) until an option is taken: WITHDRAW, DEPOSIT, MOVE
/// POKéMON, MOVE ITEMS, SEE YA! (sMainMenuTexts: a label and a description each) in the window
/// tWindowId (data[15]). The message box under it describes the option under the cursor.
std::optional<std::pair<MenuInfo, std::string>> read_pc_storage_menu(Memory& mem, const Data& d) {
    uint32_t task = d.symbol("Task_PCMainMenu");
    int state = task_data(mem, d, task, 0).value_or(-1);
    if (state != 2 && state != 3) return std::nullopt;   // handling input, or an option's error message
    constexpr int Options = 5;
    uint32_t texts = d.symbol("sMainMenuTexts");
    MenuInfo m = read_menu(mem, d, "pc_storage", false);
    m.items = menu_labels(mem, d, texts, Options);
    read_window(mem, d, task_data(mem, d, task, 15).value_or(-1), m);
    int option = std::clamp(m.cursor, 0, Options - 1);
    std::string message = rom_text(mem, d, mem.u32(texts + static_cast<uint32_t>(option * 8 + 4)));
    if (state == 3) {   // STATE_ERROR_MSG: the option chosen (tInput, data[2]) can't be done
        int input = task_data(mem, d, task, 2).value_or(-1);
        message = rom_text(mem, d, d.symbol(input == 0 ? "gText_PartyFull" : "gText_JustOnePkmn"));
    }
    return std::pair{m, message};
}

/// The player's PC (src/player_pc.c): its top menu (PlayerPCProcessMenuInput: ITEM STORAGE,
/// MAILBOX, DECORATION in the bedroom, TURN OFF; sTopMenuNumOptions entries of
/// sPlayerPCMenuActions in the order sTopMenuOptionOrder gives) and its item storage
/// (ItemStorageMenuProcessInput: sItemStorage_MenuActions, with the option under the cursor
/// described from sItemStorage_OptionDescriptions in the message box), each in the window
/// tWindowId (data[4]).
std::optional<std::pair<MenuInfo, std::string>> read_player_pc_menu(Memory& mem, const Data& d) {
    uint32_t top = d.symbol("PlayerPCProcessMenuInput"), storage = d.symbol("ItemStorageMenuProcessInput");
    if (auto window = task_data(mem, d, top, 4)) {
        MenuInfo m = read_menu(mem, d, "player_pc", false);
        m.items = menu_labels(mem, d, d.symbol("sPlayerPCMenuActions"), mem.u8(d.symbol("sTopMenuNumOptions")),
                              mem.u32(d.symbol("sTopMenuOptionOrder")));
        read_window(mem, d, *window, m);
        return std::pair{m, std::string()};
    }
    if (auto window = task_data(mem, d, storage, 4)) {
        uint32_t actions = d.symbol("sItemStorage_MenuActions");
        int count = static_cast<int>(d.sym_size("sItemStorage_MenuActions") / 8);
        MenuInfo m = read_menu(mem, d, "item_storage", false);
        m.items = menu_labels(mem, d, actions, count);
        read_window(mem, d, *window, m);
        int option = std::clamp(m.cursor, 0, count - 1);
        return std::pair{m, rom_text(mem, d, mem.u32(d.symbol("sItemStorage_OptionDescriptions") + static_cast<uint32_t>(4 * option)))};
    }
    return std::nullopt;
}

}  // namespace

const char* mode_name(Mode m) {
    switch (m) {
        case Mode::Overworld: return "Overworld";
        case Mode::Script: return "Script";
        case Mode::Menu: return "Menu";
        case Mode::Direct: return "Direct";
        case Mode::Screen: return "Screen";
        case Mode::Transition: return "Transition";
    }
    return "?";
}

std::string TextInfo::text_box(const std::string& shown, bool waiting, int lines) {
    std::string s = shown;
    auto ends = [&](const char* t) { size_t n = std::char_traits<char>::length(t); return s.size() >= n && s.compare(s.size() - n, n, t) == 0; };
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

bool frame_finished(Memory& mem, const Data& d) { return (mem.u16(d.symbol("gMain") + 0x1C) & 1) == 0; }

bool dialogue_frame_shown(Memory& mem, const Data& d) {
    uint32_t map = mem.u32(d.symbol("sGpuBgConfigs2") + 4);
    if (!in_wram(map)) return false;
    uint32_t at = map + static_cast<uint32_t>((d.constant("DLG_FRAME_CORNER_Y") * 32 + d.constant("DLG_FRAME_CORNER_X")) * 2);
    int tile = mem.u16(at) & 0x3FF;
    return tile >= d.constant("DLG_FRAME_TILE_FIRST") && tile < d.constant("DLG_FRAME_TILE_END");
}

Snapshot read_snapshot(Memory& mem, const Data& d, uint32_t frame, const Snapshot* prev) {
    auto S = [&](const char* n) { return d.symbol(n); };
    uint32_t cb2 = mem.u32(S("gMain") + 4) & ~1u;
    auto tasks = active_tasks(mem, d);
    auto has_task = [&](const char* fn) { return std::find(tasks.begin(), tasks.end(), S(fn)) != tasks.end(); };
    uint32_t sb1 = mem.u32(S("gSaveBlock1Ptr"));
    bool wram = in_wram(sb1);
    uint32_t sb2 = mem.u32(S("gSaveBlock2Ptr"));

    Snapshot s;
    s.frame = frame;
    s.window_frame = in_wram(sb2) ? (mem.u16(sb2 + d.constant("SAVEBLOCK2_OPTIONS")) >> 3) & 0x1F : 0;
    s.map_group = wram ? mem.u8(sb1 + 4) : 0;
    s.map_num = wram ? mem.u8(sb1 + 5) : 0;
    s.field_locked = mem.u8(S("sLockFieldControls")) != 0;
    s.script_running = mem.u8(S("sGlobalScriptContextStatus")) != G::ScriptContextShutdown;
    s.fading = bit(mem.u8(S("gPaletteFade") + 7), 7);
    bool in_overworld = cb2 == S("CB2_Overworld");
    bool loading_map = std::any_of(std::begin(MapLoadCallbacks), std::end(MapLoadCallbacks),
                                   [&](const char* n) { return S(n) == cb2; });
    // A battle starting: BattleTransition_StartOnField runs the field on CB2_OverworldBasic and
    // starts Task_BattleTransition. Its steps 0-1 run the intro, which flashes the field grey;
    // step 2 starts the main effect (a wipe, swirl, mugshot...) that ends in black. Through the
    // intro the field still shows as it was, so it counts as the overworld (TRANSITION). So
    // does the main effect, until the battle takes over: the snapshot says how the game's
    // screen reworks the field (field_composite), from its video state against the field as it
    // was last seen untouched (field_reference, taken on every overworld frame). Without that
    // reference (a state loaded mid-transition) it's SCREEN.
    int transition_step = cb2 == S("CB2_OverworldBasic") ? task_step(mem, d, S("Task_BattleTransition")) : -1;
    bool battle_intro = transition_step == 0 || transition_step == 1;
    int field_palettes = d.constant("FIELD_BG_PALETTES");
    if (in_overworld) s.field_reference = std::make_shared<FieldReference>(FieldReference::capture(mem, field_palettes));
    else if (prev) s.field_reference = prev->field_reference;
    if (transition_step >= 2 && s.field_reference)
        s.field_composite = std::make_shared<FieldComposite>(compose(mem, ScanlineRegisters::read(mem, hblank_writes(mem, d)),
                                                                     *s.field_reference, d.constant("FIELD_BGS"), field_palettes));
    bool field_shown = in_overworld || battle_intro || s.field_composite;

    if (field_shown || cb2 == S("BattleMainCB2")) {
        for (int slot = 0; slot < G::ObjectEventsCount; slot++)
            if (auto o = read_object(mem, d, slot)) s.objects.push_back(std::move(*o));
        uint32_t pa = S("gPlayerAvatar");
        int pslot = mem.u8(pa + 5);
        auto po = std::find_if(s.objects.begin(), s.objects.end(), [&](const ObjectInfo& o) { return o.slot == pslot; });
        if (po != s.objects.end() && po->is_player) {
            int flags = mem.u8(pa);
            uint32_t ob = S("gObjectEvents") + static_cast<uint32_t>(pslot * G::ObjectEventSize);
            int dash = d.constant("FLAG_SYS_B_DASH");
            PlayerInfo p;
            p.x = po->x;
            p.y = po->y;
            p.elevation = po->elevation;
            p.facing = po->facing;
            p.flags = flags;
            p.on_bike = (flags & (G::AvatarMachBike | G::AvatarAcroBike)) != 0;
            p.surfing = (flags & G::AvatarSurfing) != 0;
            p.moving = mem.u8(pa + 3) != 0;
            p.turning = mem.u8(pa + 2) == 1;
            p.behavior = mem.u8(ob + 0x1E);
            p.has_running_shoes = wram && flag(mem, d, sb1, dash);
            p.object_slot = pslot;
            p.gender = mem.u8(pa + 7);
            p.running = (flags & G::AvatarDash) != 0;
            s.player = p;
        }
    }

    if (field_shown) s.text = read_text(mem, d);
    if (in_overworld)
        if (auto call = read_match_call(mem, d)) s.text = call;
    if (in_overworld) s.map_popup = read_map_popup(mem, d, prev);
    if (in_overworld) s.fly = read_fly(mem, d);
    if (in_overworld) s.field_move_banner = read_field_move_banner(mem, d);
    if (has_task("Task_HandleYesNoInput")) s.menu = read_menu(mem, d, "yesno", true);
    if (has_task("Task_HandleMultichoiceInput")) {
        std::string message;
        s.menu = read_multichoice(mem, d, sb1, message);
        if (!message.empty() && s.text) s.text = TextInfo{message, message, false, false};
    }
    // menus of the game's own over the field; the message box under them describes the option
    // under the cursor, printed straight from the ROM rather than through gStringVar4
    if (field_shown) {
        auto own = read_pc_storage_menu(mem, d);
        if (!own) own = read_player_pc_menu(mem, d);
        if (own) {
            s.menu = own->first;
            if (!own->second.empty()) s.text = TextInfo{own->second, own->second, false, false};
        }
    }
    // The start menu: StartMenuTask builds and draws it, a step a frame, then switches to
    // Task_ShowStartMenu. That sets gMenuCallback = HandleStartMenuInput on its first frame
    // (step 0) and from then on runs it: HandleStartMenuInput while the list takes input, an
    // item's callback (such as the save dialog's) once one is chosen. On step 0 gMenuCallback
    // still holds the last menu's callback, so that frame counts as open too.
    bool start_menu_building = in_overworld && has_task("StartMenuTask");
    int show_step = in_overworld ? task_step(mem, d, S("Task_ShowStartMenu")) : -1;
    bool start_menu_task = show_step >= 0;
    uint32_t menu_callback = mem.u32(S("gMenuCallback")) & ~1u;
    bool start_menu_open = start_menu_task && (show_step == 0 || menu_callback == S("HandleStartMenuInput"));
    // A chosen item: HandleStartMenuInput puts the item's callback in gMenuCallback (and fades
    // out for those with a screen of their own); the menu stays on the GBA screen until that
    // callback runs, a frame later for EXIT, after the fade for the others.
    bool start_menu_chosen = start_menu_task && !start_menu_open && d.start_menu_callbacks.contains(menu_callback);
    // SAVE: StartMenuSaveCallback (the chosen item) -> SaveStartCallback -> SaveCallback, which
    // runs the dialog's step in sSaveDialogCallback each frame. Its first step,
    // SaveConfirmSaveCallback, takes the start menu down and puts up the info window and the
    // question; the menu stays until then. The dialog is a message box over the field (with a
    // yes/no menu at the questions) until SaveCallback ends: back to the start menu on NO
    // (HandleStartMenuInput), or closing it once the game is saved. (On the start menu's first
    // frame gMenuCallback may still hold SaveCallback from the last save: that's the menu.)
    uint32_t save_step = mem.u32(S("sSaveDialogCallback")) & ~1u;
    bool save_starting = start_menu_task && !start_menu_open &&
                         (menu_callback == S("SaveStartCallback") ||
                          (menu_callback == S("SaveCallback") && save_step == S("SaveConfirmSaveCallback")));
    bool save_dialog = start_menu_task && !start_menu_open && menu_callback == S("SaveCallback") && !save_starting;
    start_menu_chosen |= save_starting;
    // back from a screen it opened (bag, party...), the start menu is drawn as the field fades
    // in, and takes input once the fade is done (TRANSITION until then)
    bool start_menu_fading = in_overworld && has_task("Task_WaitForFadeShowStartMenu");
    if (start_menu_open || start_menu_fading || start_menu_chosen)
        s.menu = read_start_menu(mem, d, wram ? mem.u32(S("gSaveBlock2Ptr")) : 0);
    if (save_dialog && (save_step == S("SaveConfirmInputCallback") || save_step == S("SaveOverwriteInputCallback")))
        s.menu = read_menu(mem, d, "yesno", true);   // DisplayYesNoMenuDefaultYes / WithDefault: no task of its own
    if (save_dialog && wram && in_wram(sb2)) s.save_info = read_save_info(mem, d, sb1, sb2);
    if (cb2 == S("BattleMainCB2"))
        s.battle = BattleInfo{mem.u32(S("gBattleTypeFlags")), mem.u8(S("gBattleOutcome")), mem.u8(S("gActionSelectionCursor")),
                              mem.u8(S("gMoveSelectionCursor"))};

    s.screen = d.code_name(cb2);
    if (in_overworld) {
        if (start_menu_open) { s.mode = Mode::Menu; s.screen = "start_menu"; }
        else if (start_menu_fading || start_menu_chosen) { s.mode = Mode::Transition; s.screen = "start_menu"; }
        else if (save_dialog) { s.mode = Mode::Script; s.screen = "save"; }
        else if (s.fading) s.mode = Mode::Transition;
        else if (start_menu_task) { s.mode = Mode::Screen; s.screen = "start_menu"; }
        else if (start_menu_building) { s.mode = Mode::Transition; s.screen = "start_menu"; }
        else if (!s.field_locked) s.mode = s.player && s.player->on_bike ? Mode::Direct : Mode::Overworld;
        else if (s.script_running || s.text || s.menu) s.mode = Mode::Script;
        else s.mode = Mode::Transition;
    } else if (loading_map || battle_intro || s.field_composite) s.mode = Mode::Transition;
    else s.mode = Mode::Screen;

    s.map_name = d.map_name(s.map_group, s.map_num);
    s.map_layout_id = mem.u16(S("gMapHeader") + 0x12);
    for (uint32_t t : tasks) s.tasks.push_back(d.code_name(t));
    s.map_loaded = field_shown;
    s.map_shift = read_map_shift(mem, d, prev, field_shown, s.map_group, s.map_num);
    s.fade = battle_intro ? read_battle_intro_fade(mem, d) : read_fade(mem, d, in_overworld, loading_map, prev);
    return s;
}

// -- JSON -----------------------------------------------------------------------------------

namespace {
using Json = nlohmann::json;

Json to_json(const ScreenFade& f) { return {{"amount", f.amount}, {"r", f.r}, {"g", f.g}, {"b", f.b}}; }

Json to_json(const ObjectInfo& o) {
    return {{"slot", o.slot}, {"localId", o.local_id}, {"gfxId", o.gfx_id}, {"gfx", o.gfx}, {"x", o.x}, {"y", o.y},
            {"prevX", o.prev_x}, {"prevY", o.prev_y}, {"elevation", o.elevation},
            {"facing", static_cast<int>(o.facing)}, {"movementDir", static_cast<int>(o.movement_dir)},
            {"movementType", o.movement_type}, {"trainerType", o.trainer_type}, {"moving", o.moving},
            {"invisible", o.invisible}, {"offscreen", o.offscreen}, {"isPlayer", o.is_player}, {"jumping", o.jumping}, {"stepFrames", o.step_frames}};
}

Json to_json(const PlayerInfo& p) {
    return {{"x", p.x}, {"y", p.y}, {"elevation", p.elevation}, {"facing", static_cast<int>(p.facing)},
            {"flags", p.flags}, {"onBike", p.on_bike}, {"surfing", p.surfing}, {"moving", p.moving},
            {"turning", p.turning}, {"behavior", p.behavior}, {"hasRunningShoes", p.has_running_shoes},
            {"objectSlot", p.object_slot}, {"gender", p.gender}, {"running", p.running}};
}
}  // namespace

std::string snapshot_json(const Snapshot& s) {
    Json j = {{"frame", s.frame}, {"mode", static_cast<int>(s.mode)}, {"screen", s.screen}, {"mapGroup", s.map_group},
              {"mapNum", s.map_num}, {"mapName", s.map_name}, {"fieldLocked", s.field_locked},
              {"scriptRunning", s.script_running}, {"fading", s.fading}, {"mapLayoutId", s.map_layout_id},
              {"tasks", s.tasks}, {"mapLoaded", s.map_loaded}, {"fade", to_json(s.fade)},
              {"windowFrame", s.window_frame}};
    j["player"] = s.player ? to_json(*s.player) : Json(nullptr);
    j["objects"] = Json::array();
    for (auto& o : s.objects) j["objects"].push_back(to_json(o));
    j["text"] = s.text ? Json{{"full", s.text->full}, {"shown", s.text->shown}, {"printing", s.text->printing},
                              {"waiting", s.text->waiting}, {"kind", s.text->kind}}
                       : Json(nullptr);
    j["menu"] = s.menu ? Json{{"kind", s.menu->kind}, {"cursor", s.menu->cursor}, {"min", s.menu->min},
                              {"max", s.menu->max}, {"items", s.menu->items}, {"left", s.menu->left},
                              {"top", s.menu->top}, {"width", s.menu->width}, {"height", s.menu->height}}
                       : Json(nullptr);
    j["battle"] = s.battle ? Json{{"typeFlags", s.battle->type_flags}, {"outcome", s.battle->outcome},
                                  {"actionCursor", s.battle->action_cursor}, {"moveCursor", s.battle->move_cursor}}
                           : Json(nullptr);
    j["mapShift"] = s.map_shift ? Json{{"dx", s.map_shift->dx}, {"dy", s.map_shift->dy}} : Json(nullptr);
    if (s.save_info) {
        Json rows = Json::array();
        for (auto& r : s.save_info->rows) rows.push_back({{"label", r.label}, {"value", r.value}});
        j["saveInfo"] = {{"location", s.save_info->location}, {"rows", rows}, {"gender", s.save_info->gender}};
    } else j["saveInfo"] = nullptr;
    j["mapPopup"] = s.map_popup ? Json{{"name", s.map_popup->name}, {"theme", s.map_popup->theme}, {"shown", s.map_popup->shown}}
                                : Json(nullptr);
    j["fieldMoveBanner"] = s.field_move_banner
                               ? Json{{"left", s.field_move_banner->left}, {"top", s.field_move_banner->top},
                                      {"right", s.field_move_banner->right}, {"bottom", s.field_move_banner->bottom},
                                      {"species", s.field_move_banner->species}}
                               : Json(nullptr);
    j["fly"] = s.fly ? Json{{"phase", s.fly->phase}, {"step", s.fly->step}, {"bird", s.fly->bird}, {"birdX", s.fly->bird_x},
                            {"birdY", s.fly->bird_y}, {"rider", s.fly->rider}}
                     : Json(nullptr);
    return j.dump();
}

}  // namespace emerald
