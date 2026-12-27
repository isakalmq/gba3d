#include "emerald_reader.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <tuple>

#include "gba_video.hpp"
#include "nlohmann/json.hpp"
#include "text.hpp"

namespace emerald {

/// gTasks (struct Task: the function at 0, isActive, data[16]), read once a frame: the active
/// tasks in order, each with its function and data.
class Tasks {
public:
    struct Task {
        uint32_t func = 0;
        std::array<int16_t, 16> data{};
    };

    Tasks(Memory& mem, const Data& d) {
        const Constants& c = d.consts;
        for (int i = 0, n = static_cast<int>(d.sizes.gTasks) / c.TASK_SIZE; i < n; i++) {
            uint32_t b = d.symbols.gTasks + static_cast<uint32_t>(i * c.TASK_SIZE);
            if (mem.u8(b + static_cast<uint32_t>(c.TASK_IS_ACTIVE)) == 0) continue;
            Task t;
            t.func = mem.u32(b) & ~1u;
            for (size_t j = 0; j < t.data.size(); j++)
                t.data[j] = mem.s16(b + static_cast<uint32_t>(c.TASK_DATA) + static_cast<uint32_t>(2 * j));
            active_.push_back(t);
        }
    }

    const std::vector<Task>& active() const { return active_; }
    bool has(uint32_t func) const { return find(func) != nullptr; }
    /// data[index] of the first active task running func, or nothing if none is running.
    std::optional<int> data(uint32_t func, int index) const {
        const Task* t = find(func);
        if (!t || index < 0 || static_cast<size_t>(index) >= t->data.size()) return std::nullopt;
        return t->data[static_cast<size_t>(index)];
    }
    /// data[0] of the first active task running func (by convention the task's step), or -1.
    int step(uint32_t func) const { return data(func, 0).value_or(-1); }

private:
    const Task* find(uint32_t func) const {
        for (const auto& t : active_)
            if (t.func == func) return &t;
        return nullptr;
    }
    std::vector<Task> active_;
};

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
bool is_map_load(const Symbols& s, uint32_t cb2) {
    for (uint32_t cb : {s.CB2_LoadMap, s.CB2_DoChangeMap, s.CB2_LoadMap2, s.CB2_ChangeMapMain, s.CB2_ReturnToField,
                        s.CB2_ReturnToFieldLocal, s.CB2_ReturnToFieldLink, s.CB2_ReturnToFieldWithOpenMenu})
        if (cb == cb2) return true;
    return false;
}

std::string decode(Memory& mem, const Data& d, uint32_t addr, size_t n, size_t stop = SIZE_MAX) {
    auto raw = mem.bytes(addr, n);
    return decode_text(raw.data(), raw.size(), d.charset, stop);
}

/// An object event. Jumping: its movement action is a two-tile jump (down a ledge) still
/// under way. The game moves such an object's coordinates one tile when the jump starts and
/// the second tile halfway through (InitJump, UpdateJumpAnim), so a view can't tell a jump
/// from two steps by the coordinates alone.
std::optional<ObjectInfo> read_object(Memory& mem, const Data& d, int slot) {
    const Constants& c = d.consts;
    uint32_t b = d.symbols.gObjectEvents + static_cast<uint32_t>(slot * c.OBJECT_EVENT_SIZE);
    // the flags: active:1, singleMovementActive:1, ..., heldMovementActive:1 (bit 6),
    // heldMovementFinished:1, ..., invisible:1 (bit 13), offScreen:1, ..., isPlayer:1 (bit 16)
    uint32_t flags = mem.u32(b);
    if (!bit(static_cast<int>(flags), 0)) return std::nullopt;
    int dirs = mem.u16(b + static_cast<uint32_t>(c.OBJECT_EVENT_DIRECTIONS));
    int gfx = mem.u8(b + static_cast<uint32_t>(c.OBJECT_EVENT_GRAPHICS_ID));
    bool held_active = (flags >> 6) & 1, held_finished = (flags >> 7) & 1, single_active = (flags >> 1) & 1;
    auto gn = d.gfx_names.find(gfx);
    ObjectInfo o;
    o.slot = slot;
    o.local_id = mem.u8(b + static_cast<uint32_t>(c.OBJECT_EVENT_LOCAL_ID));
    o.gfx_id = gfx;
    o.gfx = gn != d.gfx_names.end() ? gn->second : std::to_string(gfx);
    uint32_t at = b + static_cast<uint32_t>(c.OBJECT_EVENT_COORDS),
             prev = b + static_cast<uint32_t>(c.OBJECT_EVENT_PREVIOUS_COORDS);
    o.x = mem.s16(at) - gen3::MapOffset;
    o.y = mem.s16(at + 2) - gen3::MapOffset;
    o.prev_x = mem.s16(prev) - gen3::MapOffset;
    o.prev_y = mem.s16(prev + 2) - gen3::MapOffset;
    int elevations = mem.u8(b + static_cast<uint32_t>(c.OBJECT_EVENT_ELEVATION));   // current:4, previous:4
    o.elevation = elevations & 0xF;
    o.level = elevations >> 4;
    o.facing = dir_from_byte(dirs & 0xF);
    o.movement_dir = dir_from_byte((dirs >> 4) & 0xF);
    o.movement_type = mem.u8(b + static_cast<uint32_t>(c.OBJECT_EVENT_MOVEMENT_TYPE));
    o.trainer_type = mem.u8(b + static_cast<uint32_t>(c.OBJECT_EVENT_TRAINER_TYPE));
    o.moving = (held_active && !held_finished) || single_active;
    o.invisible = (flags >> 13) & 1;
    o.offscreen = (flags >> 14) & 1;
    o.is_player = (flags >> 16) & 1;
    int action = mem.u8(b + static_cast<uint32_t>(c.OBJECT_EVENT_MOVEMENT_ACTION));
    o.jumping = held_active && !held_finished && d.ledge_jumps.contains(action);
    if (auto f = d.step_frames.find(action); held_active && !held_finished && f != d.step_frames.end())
        o.step_frames = f->second;
    return o;
}

/// The field message, while its box is on screen. sFieldMessageBoxMode says a message is
/// printing, but the game sets it back to hidden as soon as the text is out (that's what
/// waitmessage waits for), while the box stays up until the script closes it, often after
/// waiting for A; so the box counts as open while its frame is drawn.
std::optional<TextInfo> read_printer_text(Memory& mem, const Data& d, uint32_t buf, size_t size, int window);

std::optional<TextInfo> read_text(Memory& mem, const Data& d) {
    if (mem.u8(d.symbols.sFieldMessageBoxMode) == 0 && !dialogue_frame_shown(mem, d)) return std::nullopt;
    // field messages print gStringVar4 in window 0
    return read_printer_text(mem, d, d.symbols.gStringVar4, d.sizes.gStringVar4, 0);
}

/// The text in buf as the window's text printer (struct TextPrinter in sTextPrinters, the
/// current character's address first) has printed it so far.
std::optional<TextInfo> read_printer_text(Memory& mem, const Data& d, uint32_t buf, size_t size, int window) {
    const Constants& c = d.consts;
    auto raw = mem.bytes(buf, size);
    uint32_t printer = d.symbols.sTextPrinters + static_cast<uint32_t>(window * c.TEXT_PRINTER_SIZE);
    bool active = mem.u8(printer + static_cast<uint32_t>(c.TEXT_PRINTER_ACTIVE)) != 0;
    int state = mem.u8(printer + static_cast<uint32_t>(c.TEXT_PRINTER_STATE));
    uint32_t cur = mem.u32(printer);
    TextInfo t;
    t.full = decode_text(raw.data(), raw.size(), d.charset);
    t.shown = active && cur >= buf && cur < buf + raw.size() ? decode_text(raw.data(), raw.size(), d.charset, cur - buf)
                                                             : t.full;
    t.printing = active;
    // RENDER_STATE_WAIT (a wait-for-button code), RENDER_STATE_CLEAR (after a page prompt)
    // and RENDER_STATE_SCROLL_START (after a scroll prompt) all wait for A/B
    t.waiting = active &&
                (state == c.RENDER_STATE_WAIT || state == c.RENDER_STATE_CLEAR || state == c.RENDER_STATE_SCROLL_START);
    return t;
}

/// A call on the PokéNav (src/match_call.c): ExecuteMatchCall slides its window up from the
/// bottom (step 3), prints "………………" and a page prompt (step 4), then the caller's message
/// from gStringVar4 (step 5), waits for A or B, and slides the window away (steps 6-7). Both
/// print in the window tWindowId (data[2]), so with its own text printer.
std::optional<TextInfo> read_match_call(Memory& mem, const Data& d, const Tasks& tasks) {
    constexpr int SlideIn = 3, PrintMessage = 5;   // PrintIntro (4) between them
    uint32_t task = d.symbols.ExecuteMatchCall;
    int step = tasks.data(task, 0).value_or(-1);
    if (step < SlideIn || step > PrintMessage) return std::nullopt;
    int window = tasks.data(task, 2).value_or(0);
    if (window < 0 || static_cast<uint32_t>(window) >= d.sizes.sTextPrinters / d.consts.TEXT_PRINTER_SIZE)
        return std::nullopt;
    std::optional<TextInfo> t =
        step == PrintMessage
            ? read_printer_text(mem, d, d.symbols.gStringVar4, d.sizes.gStringVar4, window)
            : read_printer_text(mem, d, d.symbols.sText_PokenavCallEllipsis, d.sizes.sText_PokenavCallEllipsis, window);
    if (t) {
        t->kind = TextKind::Call;
        if (step == SlideIn) t->shown.clear();   // readied, not printed yet
    }
    return t;
}

std::string replace_all(std::string s, const std::string& from, const std::string& to) {
    for (size_t at = s.find(from); at != std::string::npos; at = s.find(from, at + to.size()))
        s.replace(at, from.size(), to);
    return s;
}

/// The start menu's items (sCurrentStartMenuActions, sNumStartMenuActions action ids,
/// labelled from the data) and its cursor (sStartMenuCursorPos).
MenuInfo read_start_menu(Memory& mem, const Data& d, uint32_t sb2) {
    int n = std::min<int>(mem.u8(d.symbols.sNumStartMenuActions), 9);
    auto actions = mem.bytes(d.symbols.sCurrentStartMenuActions, n);
    std::string name = in_wram(sb2) ? decode(mem, d, sb2 + d.consts.SAVEBLOCK2_PLAYER_NAME, 8) : "";
    MenuInfo m{MenuKind::Start, {}, mem.u8(d.symbols.sStartMenuCursorPos), 0, std::max(0, n - 1), {}};
    for (uint8_t a : actions)
        m.items.push_back(a < d.start_menu_actions.size() ? replace_all(d.start_menu_actions[a], "{PLAYER}", name)
                                                          : "#" + std::to_string(a));
    return m;
}

bool flag(Memory& mem, const Data& d, uint32_t sb1, int f) {
    return bit(mem.u8(sb1 + d.consts.SAVEBLOCK1_FLAGS + static_cast<uint32_t>(f >> 3)), f & 7);
}

/// The save dialog's info window, as ShowSaveInfoWindow and BufferSaveMenuText fill it: the
/// map's region map section name (GetMapNameGeneric), the player's name, the badge flags set,
/// the Pokédex's caught count once the player has one, and the play time.
SaveInfo read_save_info(Memory& mem, const Data& d, uint32_t sb1, uint32_t sb2) {
    auto L = [&](const char* n) {   // all four are there: Data::parse checks
        auto it = d.save_info_labels.find(n);
        return it != d.save_info_labels.end() ? it->second : std::string(n);
    };
    SaveInfo info;
    int sec = mem.u8(d.symbols.gMapHeader + d.consts.MAPHEADER_REGION_MAP_SECTION);
    info.location = static_cast<size_t>(sec) < d.map_sections.size() ? d.map_sections[sec] : "";
    info.rows.push_back({L("player"), decode(mem, d, sb2 + d.consts.SAVEBLOCK2_PLAYER_NAME, 8)});
    int badges = 0;
    for (int f = d.consts.FLAG_BADGE01_GET, end = f + d.consts.NUM_BADGES; f < end; f++) badges += flag(mem, d, sb1, f);
    info.rows.push_back({L("badges"), std::to_string(badges)});
    if (flag(mem, d, sb1, d.consts.FLAG_SYS_POKEDEX_GET)) {
        // GetSetPokedexFlag(FLAG_GET_CAUGHT): the owned bit, which counts only while all three
        // copies of the seen bit agree with it
        uint32_t dex = sb2 + d.consts.SAVEBLOCK2_POKEDEX;
        int n = d.consts.NUM_DEX_FLAG_BYTES;
        auto owned = mem.bytes(dex + static_cast<uint32_t>(d.consts.POKEDEX_OWNED), n);
        auto seen = mem.bytes(dex + static_cast<uint32_t>(d.consts.POKEDEX_SEEN), n);
        auto seen1 = mem.bytes(sb1 + d.consts.SAVEBLOCK1_SEEN1, n);
        auto seen2 = mem.bytes(sb1 + d.consts.SAVEBLOCK1_SEEN2, n);
        auto caught = [&](int national) {
            size_t i = (national - 1) >> 3;
            int m = 1 << ((national - 1) & 7);
            if (i >= owned.size()) return false;
            return (owned[i] & m) && (seen[i] & m) && (seen1[i] & m) && (seen2[i] & m);
        };
        int nat_var = d.consts.VAR_NATIONAL_DEX - 0x4000;
        bool national =
            mem.u8(dex + static_cast<uint32_t>(d.consts.POKEDEX_NATIONAL_MAGIC)) == d.consts.NATIONAL_DEX_MAGIC &&
            mem.u16(sb1 + d.consts.SAVEBLOCK1_VARS + static_cast<uint32_t>(nat_var * 2)) ==
                d.consts.NATIONAL_DEX_VAR_VALUE &&
            flag(mem, d, sb1, d.consts.FLAG_SYS_NATIONAL_DEX);
        int count = 0;
        if (national)
            for (int s = 1; s <= d.consts.NATIONAL_DEX_COUNT; s++) count += caught(s);
        else
            for (int s : d.regional_dex) count += caught(s);
        info.rows.push_back({L("pokedex"), std::to_string(count)});
    }
    int hours = mem.u16(sb2 + d.consts.SAVEBLOCK2_PLAY_TIME_HOURS),
        minutes = mem.u8(sb2 + d.consts.SAVEBLOCK2_PLAY_TIME_MINUTES);
    char time[32];
    std::snprintf(time, sizeof time, "%d:%02d", hours, minutes);
    info.rows.push_back({L("time"), time});
    info.gender = mem.u8(sb2 + d.consts.SAVEBLOCK2_PLAYER_GENDER);
    return info;
}

/// Walking across a connection loads the next map in the middle of the overworld loop
/// (CameraMove -> LoadMapFromCameraTransition) and moves every object by the same amount;
/// gCamera (struct Camera: active:1, then s32 x and y) holds old minus new. Only a map
/// change between two loaded snapshots is a connection: a warp always goes through the
/// map-load callbacks, and gCamera.active stays set until the player next moves a tile.
std::optional<MapShift> read_map_shift(Memory& mem, const Data& d, const Snapshot* prev, bool loaded, int group,
                                       int num) {
    if (!prev || !prev->map_loaded || !loaded || (prev->map_group == group && prev->map_num == num))
        return std::nullopt;
    uint32_t cam = d.symbols.gCamera;
    if ((mem.u8(cam) & 1) == 0) return std::nullopt;
    return MapShift{static_cast<int32_t>(0u - mem.u32(cam + static_cast<uint32_t>(d.consts.CAMERA_X))),
                    static_cast<int32_t>(0u - mem.u32(cam + static_cast<uint32_t>(d.consts.CAMERA_Y)))};
}

uint8_t channel(int v) { return static_cast<uint8_t>(v * 255 / 31); }

/// The screen fade from gPaletteFade (struct PaletteFadeControl: u32 selected palettes first;
/// a u16 of delayCounter:6, y:5, targetY:5; one of blendColor:15, active:1; mode in bits 8-9
/// of another). A normal fade blends the selected palettes y/16 of the way to blendColor. A fade of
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
    uint32_t a = d.symbols.gPaletteFade;
    uint32_t selected = mem.u32(a);
    const Constants& c = d.consts;
    int y = (mem.u16(a + static_cast<uint32_t>(c.PALETTE_FADE_COUNTERS)) >> 6) & 31;
    int color = mem.u16(a + static_cast<uint32_t>(c.PALETTE_FADE_COLOR)) & 0x7FFF;
    int mode = (mem.u16(a + static_cast<uint32_t>(c.PALETTE_FADE_MODE)) >> 8) & 3;
    if (mode != 0 || y == 0 || (selected != 0 && (selected & 0xFFFF) != 0xFFFF)) return {};
    return {std::min(y, 16) / 16.0f, channel(color & 31), channel((color >> 5) & 31), channel((color >> 10) & 31)};
}

/// What the battle transitions' HBlank handlers (gMain.hblankCallback, src/battle_transition.c)
/// write after each line: BG1-3's horizontal (Swirl, Slice) or vertical (Shuffle, Ripple)
/// scroll, BLDY (WhiteBarsFade) or BG0's vertical scroll (FrontierLogoWave) from
/// gScanlineEffectRegBuffers[1][VCOUNT]; BG0's horizontal scroll from sTransitionData's
/// BG0HOFS_Lower above the middle line and BG0HOFS_Upper below (Mugshots). The
/// rest of their work goes through HBlank DMA, which the video model reads itself.
std::vector<HBlankWrite> hblank_writes(Memory& mem, const Data& d) {
    std::vector<HBlankWrite> out;
    uint32_t cb = mem.u32(d.symbols.gMain + static_cast<uint32_t>(d.consts.MAIN_HBLANK_CALLBACK)) & ~1u;
    if (cb == 0) return out;
    uint32_t buf = d.symbols.gScanlineEffectRegBuffers + d.sizes.gScanlineEffectRegBuffers / 2;   // [1] of 2
    auto all = [&](std::initializer_list<int> regs) {
        for (int line = 0; line < gba::Height - 1; line++) {
            uint16_t v = mem.u16(buf + static_cast<uint32_t>(2 * line));
            for (int r : regs) out.push_back({line, r, v});
        }
    };
    using namespace gba;
    if (cb == d.symbols.HBlankCB_Swirl || cb == d.symbols.HBlankCB_Slice) all({bg_hofs(1), bg_hofs(2), bg_hofs(3)});
    else if (cb == d.symbols.HBlankCB_Shuffle || cb == d.symbols.HBlankCB_Ripple)
        all({bg_vofs(1), bg_vofs(2), bg_vofs(3)});
    else if (cb == d.symbols.HBlankCB_WhiteBarsFade) all({BLDY});
    else if (cb == d.symbols.HBlankCB_FrontierLogoWave) all({BG0VOFS});
    else if (cb == d.symbols.HBlankCB_Mugshots) {
        uint32_t td = mem.u32(d.symbols.sTransitionData);
        if (!in_wram(td)) return out;
        uint16_t lower = mem.u16(td + static_cast<uint32_t>(d.consts.TRANSITION_DATA_BG0HOFS_LOWER));
        uint16_t upper = mem.u16(td + static_cast<uint32_t>(d.consts.TRANSITION_DATA_BG0HOFS_UPPER));
        for (int line = 0; line < Height - 1; line++) out.push_back({line, BG0HOFS, line < Height / 2 ? lower : upper});
    }
    return out;
}

/// The grey flashes that open a battle's transition: Task_BattleTransition_Intro blends every
/// palette tBlend/16 (data[7]) of the way to RGB(11, 11, 11) with BlendPalettes, not through
/// gPaletteFade.
ScreenFade read_battle_intro_fade(const Data& d, const Tasks& tasks) {
    int blend = tasks.data(d.symbols.Task_BattleTransition_Intro, 7).value_or(0);
    if (blend <= 0) return {};
    return {std::min(blend, 16) / 16.0f, channel(11), channel(11), channel(11)};
}

/// The map name pop-up (src/map_name_popup.c). Task_MapNamePopUpWindow waits 30 frames, prints
/// the name (GetMapName of gMapHeader.regionMapSectionId) and slides the window down from 40
/// pixels above the screen (tYOffset, data[2]), 2 pixels a frame, holds it, and slides it back
/// up. A map entered while one shows hurries it out, then shows the new one. The window keeps
/// the name it was printed with, so a pop-up still on screen keeps the name it had.
std::optional<MapPopup> read_map_popup(Memory& mem, const Data& d, const Tasks& tasks, const Snapshot* prev) {
    constexpr int SlideIn = 0, Wait = 1, SlideOut = 2, Offscreen = 40;
    uint32_t func = d.symbols.Task_MapNamePopUpWindow;
    auto state = tasks.data(func, 0);
    if (!state || (*state != SlideIn && *state != Wait && *state != SlideOut)) return std::nullopt;
    int y = std::clamp<int>(tasks.data(func, 2).value_or(Offscreen), 0, Offscreen);
    MapPopup p;
    if (prev && prev->map_popup) {
        p = *prev->map_popup;
    } else {
        size_t sec = mem.u8(d.symbols.gMapHeader + d.consts.MAPHEADER_REGION_MAP_SECTION);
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
std::optional<FieldMoveBanner> read_field_move_banner(Memory& mem, const Data& d, const Tasks& tasks) {
    constexpr uint32_t Win0H = 0x04000040, Win0V = 0x04000044;
    constexpr int Width = gba::Width, Height = gba::Height, MonSprite = 15;
    const Constants& c = d.consts;
    uint32_t outdoors = d.symbols.Task_FieldMoveShowMonOutdoors, indoors = d.symbols.Task_FieldMoveShowMonIndoors;
    auto mon = tasks.data(outdoors, MonSprite);
    bool inside = !mon;
    if (inside) mon = tasks.data(indoors, MonSprite);
    if (!mon) return std::nullopt;
    FieldMoveBanner b;
    if (inside) b = {0, Height / 4, Width, Height - Height / 4};
    else {
        // the window is the banner from CreateBanner to ShrinkBanner (steps 2 to 4); before,
        // it still has whatever the field last set, and after, it is opened to the whole screen
        constexpr int CreateBanner = 2, ShrinkBanner = 4;
        int step = tasks.data(outdoors, 0).value_or(-1);
        if (step < CreateBanner || step > ShrinkBanner) return std::nullopt;
        uint16_t h = mem.u16(Win0H), v = mem.u16(Win0V);
        b.left = std::min(h >> 8, Width), b.right = std::min(h & 0xFF, Width);
        b.top = std::min(v >> 8, Height), b.bottom = std::min(v & 0xFF, Height);
        if (b.right <= b.left || b.bottom <= b.top) return std::nullopt;   // not drawn yet, or closed
    }
    if (*mon >= 0 && *mon < c.MAX_SPRITES)
        b.species = mem.u16(d.symbols.gSprites + static_cast<uint32_t>(*mon * c.SPRITE_SIZE + c.SPRITE_DATA));
    return b;
}

/// Fly (src/field_effect.c): Task_FlyOut runs its steps (tState, data[0]) before the warp,
/// Task_FlyIn after it. The bird is a sprite (gSprites[tBirdSpriteId], data[1]) from the step
/// that lets it out of its ball (out: after bird_leave_ball) to the one that destroys it (in:
/// wait_bird_return), positioned on the screen (x + x2, y + y2 of struct Sprite). While
/// it swoops with the player on it, SpriteCB_FlyBirdSwoopDown's sPlayerSpriteId (data[6]) is the
/// player's sprite rather than MAX_SPRITES.
std::optional<Fly> read_fly(Memory& mem, const Data& d, const Tasks& tasks) {
    const Constants& c = d.consts;
    uint32_t out = d.symbols.Task_FlyOut, in = d.symbols.Task_FlyIn;
    auto step = tasks.data(out, 0);
    bool landing = !step;
    if (landing) step = tasks.data(in, 0);
    if (!step) return std::nullopt;
    const auto& names = landing ? d.fly_in_steps : d.fly_out_steps;
    Fly f;
    f.phase = landing ? "in" : "out";
    f.step = *step >= 0 && static_cast<size_t>(*step) < names.size() ? names[static_cast<size_t>(*step)] : "";
    int bird = tasks.data(landing ? in : out, 1).value_or(-1);
    // the bird is made as the step that creates it ends, and destroyed as the one that waits
    // for it to go back in its ball ends
    auto index = [&](const char* name) {
        return static_cast<int>(std::find(names.begin(), names.end(), name) - names.begin());
    };
    bool exists = landing ? *step > index("bird_swoop_down") && *step <= index("wait_bird_return")
                          : *step > index("bird_leave_ball");
    if (exists && bird >= 0 && bird < c.MAX_SPRITES) {
        uint32_t sp = d.symbols.gSprites + static_cast<uint32_t>(bird * c.SPRITE_SIZE);
        uint32_t pos = sp + static_cast<uint32_t>(c.SPRITE_POS);
        uint8_t flags = mem.u8(sp + static_cast<uint32_t>(c.SPRITE_FLAGS));
        bool in_use = flags & 1, invisible = flags & 4;
        if (in_use && !invisible) {
            f.bird = true;
            f.bird_x = static_cast<float>(mem.s16(pos) + mem.s16(pos + 4) - c.PLAYER_SCREEN_X) / 16.f;
            f.bird_y = static_cast<float>(mem.s16(pos + 2) + mem.s16(pos + 6) - c.PLAYER_SCREEN_Y) / 16.f;
            f.rider =
                (mem.u32(sp + static_cast<uint32_t>(c.SPRITE_CALLBACK)) & ~1u) == d.symbols.SpriteCB_FlyBirdSwoopDown &&
                mem.s16(sp + static_cast<uint32_t>(c.SPRITE_DATA + 6 * 2)) != c.MAX_SPRITES;
        }
    }
    return f;
}

/// The map pixel that sprites of the field are placed on, found again from where they are now.
/// SetSpritePosToMapCoords places them: a map position's pixel, less the camera's
/// (gSaveBlock1Ptr->pos), gTotalCameraPixelOffset and how far gFieldCamera is into a step (a tile
/// more while it moves). Turned round, that gives each sprite's place on the map whatever the
/// camera did since.
class FieldSprites {
public:
    FieldSprites(Memory& mem, const Data& d, uint32_t sb1) : mem_(mem), d_(d) {
        const Constants& c = d.consts;
        auto camera = [&](int fc, int total, int pos) {
            // SetSpritePosToMapCoords: a sprite's x is ((mapX - pos.x) << 4) - total - fc + (16 if
            // fc > 0, -16 if fc < 0), in s16 arithmetic
            int adjust = fc > 0 ? 16 : fc < 0 ? -16 : 0;
            return std::pair{static_cast<int>(static_cast<int16_t>(total + fc - adjust)), pos * 16};
        };
        uint32_t cam = d.symbols.gFieldCamera;
        std::tie(dx_, px_) =
            camera(static_cast<int32_t>(mem.u32(cam + static_cast<uint32_t>(c.FIELD_CAMERA_X))),
                   mem.u16(d.symbols.gTotalCameraPixelOffsetX), mem.s16(sb1 + static_cast<uint32_t>(c.SAVEBLOCK1_POS)));
        std::tie(dy_, py_) = camera(static_cast<int32_t>(mem.u32(cam + static_cast<uint32_t>(c.FIELD_CAMERA_Y))),
                                    mem.u16(d.symbols.gTotalCameraPixelOffsetY),
                                    mem.s16(sb1 + static_cast<uint32_t>(c.SAVEBLOCK1_POS + 2)));
    }

    /// The addresses of the sprites in use that follow the camera (coordOffsetEnabled).
    std::vector<uint32_t> all() const {
        const Constants& c = d_.consts;
        std::vector<uint32_t> out;
        for (int i = 0; i < c.MAX_SPRITES; i++) {
            uint32_t sp = d_.symbols.gSprites + static_cast<uint32_t>(i * c.SPRITE_SIZE);
            uint8_t flags = mem_.u8(sp + static_cast<uint32_t>(c.SPRITE_FLAGS));
            if ((flags & 1) && (flags & 2)) out.push_back(sp);   // inUse, coordOffsetEnabled
        }
        return out;
    }

    /// Which template a sprite was made from.
    uint32_t made_from(uint32_t sp) const { return mem_.u32(sp + static_cast<uint32_t>(d_.consts.SPRITE_TEMPLATE)); }

    /// The map pixel of a sprite's middle, from the map's north west corner.
    std::pair<int, int> pixel(uint32_t sp) const {
        uint32_t pos = sp + static_cast<uint32_t>(d_.consts.SPRITE_POS);
        return {static_cast<int16_t>(mem_.s16(pos) + mem_.s16(pos + 4) + dx_) + px_ - 16 * gen3::MapOffset,
                static_cast<int16_t>(mem_.s16(pos + 2) + mem_.s16(pos + 6) + dy_) + py_ - 16 * gen3::MapOffset};
    }

private:
    Memory& mem_;
    const Data& d_;
    int dx_ = 0, dy_ = 0, px_ = 0, py_ = 0;
};

/// Footprints, tire tracks and ripples (src/field_effect_helpers.c): sprites made from the
/// templates in Data::marks, among all the game's sprites. Footprints and tire tracks lie at the
/// middle of a tile (SetSpritePosToOffsetMapCoords, 8 pixels in); their animation says which way
/// (Data::marks), and their data[1] counts their frames (FadeFootprintsTireTracks_Step0/1). A
/// ripple plays its frames once (WaitFieldEffectSpriteAnim): how far it got is its age and its
/// picture.
std::vector<GroundMark> read_marks(Memory& mem, const Data& d, uint32_t sb1) {
    const Constants& c = d.consts;
    const MarkData& md = d.marks;
    std::vector<GroundMark> out;
    if (!in_wram(sb1)) return out;
    const FieldSprites sprites(mem, d, sb1);
    for (uint32_t sp : sprites.all()) {
        auto kind = md.templates.find(sprites.made_from(sp));
        if (kind == md.templates.end()) continue;
        GroundMark m;
        m.kind = kind->second;
        auto [x, y] = sprites.pixel(sp);
        m.x = static_cast<float>(x - 8) / 16.f;
        m.y = static_cast<float>(y - 8) / 16.f;
        uint32_t anim = sp + static_cast<uint32_t>(c.SPRITE_ANIM);
        auto num = static_cast<size_t>(mem.u8(anim));
        if (m.kind == MarkKind::Ripple) {
            auto cmd = static_cast<size_t>(mem.u8(anim + 1));
            int delay = mem.u8(anim + 2) & 0x3F;
            for (size_t k = 0; k < md.ripple_frames.size(); k++) {
                m.life += md.ripple_frames[k];
                if (k < cmd) m.age += md.ripple_frames[k];
                else if (k == cmd) {
                    m.picture_age = std::max(0, md.ripple_frames[k] - delay);
                    m.picture_frames = std::max(1, md.ripple_frames[k]);
                    m.age += m.picture_age;
                    m.picture = md.ripple_images[k];
                    if (k + 1 < md.ripple_images.size()) m.next_picture = md.ripple_images[k + 1];
                }
            }
            m.fade_from = m.life;
        } else {
            m.age = mem.s16(sp + static_cast<uint32_t>(c.SPRITE_DATA + md.track_timer * 2));
            m.life = md.track_frames;
            m.fade_from = md.track_flicker_from;
            if (m.kind == MarkKind::TireTracks) {
                if (num < md.tire_track_edges.size()) std::tie(m.edge_a, m.edge_b) = md.tire_track_edges[num];
            } else if (num < md.footprint_dirs.size()) m.dir = md.footprint_dirs[num];
        }
        out.push_back(m);
    }
    return out;
}

/// The clouds mirrored in still water (src/field_weather_effect.c, WEATHER_SUNNY_CLOUDS): sprites
/// made from one template, which UpdateCloudSprite moves a pixel west every other frame. They
/// blend with the water behind them (ST_OAM_OBJ_BLEND), as much as the weather last set BLDALPHA
/// to, which fades them in and out. Nothing ever takes one back to the east: the hardware keeps
/// only 9 bits of a sprite's x and 8 of its y, so each comes round again every 512 by 256 pixels.
CloudReflections read_clouds(Memory& mem, const Data& d, uint32_t sb1) {
    constexpr int RepeatX = 512, RepeatY = 256;
    const CloudData& cd = d.clouds;
    CloudReflections out;
    if (!in_wram(sb1)) return out;
    out.repeat_x = RepeatX / 16.f;
    out.repeat_y = RepeatY / 16.f;
    out.speed = static_cast<float>(cd.step_pixels) / static_cast<float>(cd.step_frames) / 16.f;
    const FieldSprites sprites(mem, d, sb1);
    for (uint32_t sp : sprites.all()) {
        if (sprites.made_from(sp) != cd.sprite_template) continue;
        auto [x, y] = sprites.pixel(sp);
        // between two steps it is on its way to the next (data[0] is 1 on the frame it steps)
        int since = mem.s16(sp + static_cast<uint32_t>(d.consts.SPRITE_DATA + cd.step_timer * 2)) == 1 ? 0 : 1;
        float at = static_cast<float>(x - 8) / 16.f + static_cast<float>(since) * out.speed;
        float across = std::fmod(at, out.repeat_x), down = std::fmod(static_cast<float>(y - 8) / 16.f, out.repeat_y);
        out.clouds.push_back({across < 0 ? across + out.repeat_x : across, down < 0 ? down + out.repeat_y : down});
    }
    if (!out.clouds.empty())
        out.opacity = static_cast<float>(std::min(mem.u16(gba::Io + gba::BLDALPHA) & 31, 16)) / 16.f;
    return out;
}

/// Doors (src/field_door.c). Task_AnimateDoor steps through a list of pictures (struct
/// DoorAnimFrame: a u8 of how long it stays, one frame more in fact, and the picture's offset;
/// a time of 0 ends the list), which one says whether it opens or closes: tFrameId (data[4])
/// and tCounter (data[5]) are how far it got, tX and tY (data[6] and [7]) the door's tile in
/// the map buffer. Between opening and closing the door just stands drawn open, with nothing
/// in memory to say so, so it carries over from the previous snapshot. The player coming out
/// of one starts with it open: Task_ExitDoor (src/field_screen_effect.c) draws it so in its
/// step 0 and closes it at the end of step 2 (tState, data[0]; the tile in data[2] and [3]).
std::vector<Door> read_doors(Memory& mem, const Data& d, const Tasks& tasks, const Snapshot& s, const Snapshot* prev) {
    std::vector<Door> out;
    auto known = [&](int x, int y) {
        return std::any_of(out.begin(), out.end(), [&](const Door& o) { return o.x == x && o.y == y; });
    };
    const Symbols& sym = d.symbols;
    for (const auto& t : tasks.active()) {
        if (t.func != sym.Task_AnimateDoor) continue;
        auto half = [&](size_t i) { return static_cast<uint32_t>(static_cast<uint16_t>(t.data[i])); };
        uint32_t frames = half(0) << 16 | half(1);
        bool opening = frames == sym.sDoorOpenAnimFrames || frames == sym.sBigDoorOpenAnimFrames;
        if (!opening && frames != sym.sDoorCloseAnimFrames && frames != sym.sBigDoorCloseAnimFrames) continue;
        constexpr int Stride = 4, MaxFrames = 8;
        int total = 0, gone = t.data[5];
        for (int i = 0; i < MaxFrames; i++) {
            int time = mem.u8(frames + static_cast<uint32_t>(i * Stride));
            if (time == 0) break;
            if (i < t.data[4]) gone += time + 1;
            total += time + 1;
        }
        if (total == 0) continue;
        float done = std::clamp(static_cast<float>(gone) / static_cast<float>(total), 0.f, 1.f);
        float speed = 1.f / static_cast<float>(total);
        out.push_back({t.data[6] - gen3::MapOffset, t.data[7] - gen3::MapOffset, opening ? done : 1 - done,
                       opening ? speed : -speed});
    }
    int leaving = tasks.step(sym.Task_ExitDoor);
    if (leaving == 1 || leaving == 2) {
        int x = tasks.data(sym.Task_ExitDoor, 2).value_or(0) - gen3::MapOffset;
        int y = tasks.data(sym.Task_ExitDoor, 3).value_or(0) - gen3::MapOffset;
        if (!known(x, y)) out.push_back({x, y, 1, 0});
    }
    if (prev && prev->map_loaded && prev->map_group == s.map_group && prev->map_num == s.map_num)
        for (const Door& was : prev->doors)
            if (was.speed >= 0 && !known(was.x, was.y)) out.push_back({was.x, was.y, 1, 0});
    return out;
}

MenuInfo read_menu(Memory& mem, const Data& d, MenuKind kind, bool yes_no_items, std::string id = {}) {
    // cursorPos, minCursorPos, maxCursorPos: s8 each
    uint32_t m = d.symbols.sMenu + static_cast<uint32_t>(d.consts.MENU_CURSOR_POS);
    MenuInfo info{kind,
                  std::move(id),
                  static_cast<int8_t>(mem.u8(m)),
                  static_cast<int8_t>(mem.u8(m + 1)),
                  static_cast<int8_t>(mem.u8(m + 2)),
                  {}};
    if (yes_no_items) info.items = d.yes_no;
    return info;
}

/// The player's name as the game stores it (up to 7 characters and EOS).
std::vector<uint8_t> player_name_bytes(Memory& mem, const Data& d) {
    uint32_t sb2 = mem.u32(d.symbols.gSaveBlock2Ptr);
    if (!in_wram(sb2)) return {};
    auto name = mem.bytes(sb2 + d.consts.SAVEBLOCK2_PLAYER_NAME, 8);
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
    return decode_text(text.data(), text.size(), d.charset);
}

/// The labels of `count` MenuActions (the label's address, the callback) in a table at
/// `table`, or of the entries `order` lists (u8 indices) when it is given. Tables of another
/// stride (a label and a description) pass it.
std::vector<std::string> menu_labels(Memory& mem, const Data& d, uint32_t table, int count, uint32_t order = 0,
                                     int stride = 0) {
    if (stride <= 0) stride = d.consts.MENU_ACTION_SIZE;
    std::vector<std::string> out;
    for (int i = 0; i < std::clamp(count, 0, 16); i++) {
        int entry = order ? mem.u8(order + static_cast<uint32_t>(i)) : i;
        out.push_back(rom_text(mem, d, mem.u32(table + static_cast<uint32_t>(entry * stride))));
    }
    return out;
}

/// The window's inside, in tiles (gWindows[id].window: bg, tilemapLeft, tilemapTop, width, height).
void read_window(Memory& mem, const Data& d, int window_id, MenuInfo& m) {
    if (window_id < 0 || static_cast<uint32_t>(window_id) >= d.sizes.gWindows / d.consts.WINDOW_SIZE) return;
    uint32_t w = d.symbols.gWindows + static_cast<uint32_t>(window_id * d.consts.WINDOW_SIZE);
    if (mem.u8(w) == 0xFF) return;   // DUMMY_WIN_TEMPLATE: no window there
    m.left = mem.u8(w + 1);
    m.top = mem.u8(w + 2);
    m.width = mem.u8(w + 3);
    m.height = mem.u8(w + 4);
}

/// A script's multichoice (src/script_menu.c): the list is sMultichoiceLists[tMultichoiceId]
/// (data[7]; struct MultichoiceListStruct: the MenuActions' address, and their count) in the
/// window tWindowId (data[6]). The PC's list is filled by CreatePCMultichoice instead: the box
/// owner's PC (Lanette's once the player has met her), the player's PC, the Hall of Fame once
/// the game is clear, and LOG OFF. It writes the player's PC's name into gStringVar4 to print it,
/// so the message box's question, which came from there, is no longer in it: `message` gets
/// the question (EventScript_PCMainMenu's gText_WhichPCShouldBeAccessed) instead.
MenuInfo read_multichoice(Memory& mem, const Data& d, const Tasks& tasks, uint32_t sb1, std::string& message) {
    uint32_t task = d.symbols.Task_HandleMultichoiceInput;
    MenuInfo m = read_menu(mem, d, MenuKind::Multichoice, false);
    int id = tasks.data(task, 7).value_or(-1);
    if (id == d.consts.MULTI_PC) {
        uint32_t names = d.symbols.sPCNameStrings;   // SOMEONE'S, LANETTE'S, {PLAYER}'s, LOG OFF
        auto name = [&](int i) { return rom_text(mem, d, mem.u32(names + static_cast<uint32_t>(4 * i))); };
        bool lanette = in_wram(sb1) && flag(mem, d, sb1, d.consts.FLAG_SYS_PC_LANETTE);
        m.items = {name(lanette ? 1 : 0), name(2)};
        if (in_wram(sb1) && flag(mem, d, sb1, d.consts.FLAG_SYS_GAME_CLEAR))
            m.items.push_back(rom_text(mem, d, d.symbols.gText_HallOfFame));
        m.items.push_back(name(3));
        message = rom_text(mem, d, d.symbols.gText_WhichPCShouldBeAccessed);
    } else if (int size = d.consts.MULTICHOICE_LIST_SIZE;
               id >= 0 && static_cast<uint32_t>(id * size) < d.sizes.sMultichoiceLists) {
        uint32_t list = d.symbols.sMultichoiceLists + static_cast<uint32_t>(id * size);
        m.items =
            menu_labels(mem, d, mem.u32(list), mem.u8(list + static_cast<uint32_t>(d.consts.MULTICHOICE_LIST_COUNT)));
    }
    read_window(mem, d, tasks.data(task, 6).value_or(-1), m);
    return m;
}

/// The Pokémon Storage System's menu (Task_PCMainMenu, src/pokemon_storage_system.c), from its
/// input step (STATE_HANDLE_INPUT, 2) until an option is taken: WITHDRAW, DEPOSIT, MOVE
/// POKéMON, MOVE ITEMS, SEE YA! (sMainMenuTexts: a label and a description each) in the window
/// tWindowId (data[15]). The message box under it describes the option under the cursor.
std::optional<std::pair<MenuInfo, std::string>> read_pc_storage_menu(Memory& mem, const Data& d, const Tasks& tasks) {
    uint32_t task = d.symbols.Task_PCMainMenu;
    int state = tasks.data(task, 0).value_or(-1);
    if (state != 2 && state != 3) return std::nullopt;   // handling input, or an option's error message
    constexpr int Stride = 8;   // a label's address and a description's
    const int Options = static_cast<int>(d.sizes.sMainMenuTexts) / Stride;
    uint32_t texts = d.symbols.sMainMenuTexts;
    MenuInfo m = read_menu(mem, d, MenuKind::Game, false, "pc_storage");
    m.items = menu_labels(mem, d, texts, Options, 0, Stride);
    read_window(mem, d, tasks.data(task, 15).value_or(-1), m);
    int option = std::clamp(m.cursor, 0, Options - 1);
    std::string message = rom_text(mem, d, mem.u32(texts + static_cast<uint32_t>(option * Stride + 4)));
    if (state == 3) {   // STATE_ERROR_MSG: the option chosen (tInput, data[2]) can't be done
        int input = tasks.data(task, 2).value_or(-1);
        message = rom_text(mem, d, (input == 0 ? d.symbols.gText_PartyFull : d.symbols.gText_JustOnePkmn));
    }
    return std::pair{m, message};
}

/// The player's PC (src/player_pc.c): its top menu (PlayerPCProcessMenuInput: ITEM STORAGE,
/// MAILBOX, DECORATION in the bedroom, TURN OFF; sTopMenuNumOptions entries of
/// sPlayerPCMenuActions in the order sTopMenuOptionOrder gives) and its item storage
/// (ItemStorageMenuProcessInput: sItemStorage_MenuActions, with the option under the cursor
/// described from sItemStorage_OptionDescriptions in the message box), each in the window
/// tWindowId (data[4]).
std::optional<std::pair<MenuInfo, std::string>> read_player_pc_menu(Memory& mem, const Data& d, const Tasks& tasks) {
    uint32_t top = d.symbols.PlayerPCProcessMenuInput, storage = d.symbols.ItemStorageMenuProcessInput;
    if (auto window = tasks.data(top, 4)) {
        MenuInfo m = read_menu(mem, d, MenuKind::Game, false, "player_pc");
        m.items = menu_labels(mem, d, d.symbols.sPlayerPCMenuActions, mem.u8(d.symbols.sTopMenuNumOptions),
                              mem.u32(d.symbols.sTopMenuOptionOrder));
        read_window(mem, d, *window, m);
        return std::pair{m, std::string()};
    }
    if (auto window = tasks.data(storage, 4)) {
        uint32_t actions = d.symbols.sItemStorage_MenuActions;
        int count = static_cast<int>(d.sizes.sItemStorage_MenuActions) / d.consts.MENU_ACTION_SIZE;
        MenuInfo m = read_menu(mem, d, MenuKind::Game, false, "item_storage");
        m.items = menu_labels(mem, d, actions, count);
        read_window(mem, d, *window, m);
        int option = std::clamp(m.cursor, 0, count - 1);
        return std::pair{
            m,
            rom_text(mem, d, mem.u32(d.symbols.sItemStorage_OptionDescriptions + static_cast<uint32_t>(4 * option)))};
    }
    return std::nullopt;
}

}  // namespace

bool frame_finished(Memory& mem, const Data& d) {
    // gMain.intrCheck: the VBlank bit stays set until the game's main loop waits for VBlank
    return (mem.u16(d.symbols.gMain + static_cast<uint32_t>(d.consts.MAIN_INTR_CHECK)) & 1) == 0;
}

bool dialogue_frame_shown(Memory& mem, const Data& d) {
    uint32_t map = mem.u32(d.symbols.sGpuBgConfigs2 + static_cast<uint32_t>(d.consts.BG_CONFIG2_TILEMAP));   // BG0's
    if (!in_wram(map)) return false;
    uint32_t at = map + static_cast<uint32_t>((d.consts.DLG_FRAME_CORNER_Y * 32 + d.consts.DLG_FRAME_CORNER_X) * 2);
    int tile = mem.u16(at) & 0x3FF;
    return tile >= d.consts.DLG_FRAME_TILE_FIRST && tile < d.consts.DLG_FRAME_TILE_END;
}

Snapshot read_snapshot(Memory& mem, const Data& d, uint32_t frame, const Snapshot* prev) {
    return EmeraldReader(mem, d).read(frame, prev);
}

/// What one frame's reading works out before it decides the mode.
struct EmeraldReader::Frame {
    explicit Frame(Memory& mem, const Data& d) : tasks(mem, d) {}
    Tasks tasks;
    uint32_t cb2 = 0, sb1 = 0, sb2 = 0;
    bool wram = false;   // the save block is there (in EWRAM)
    bool in_overworld = false, loading_map = false, battle_intro = false, field_shown = false;
};

/// The start menu and the save dialog it opens, worked out from their tasks and callbacks.
struct EmeraldReader::StartMenu {
    bool building = false, task = false, open = false, chosen = false, fading = false;
    bool save_dialog = false;
    uint32_t save_step = 0;
};

Snapshot EmeraldReader::read(uint32_t frame, const Snapshot* prev) const {
    const Constants& c = d.consts;
    Frame f(mem, d);
    f.cb2 = mem.u32(d.symbols.gMain + static_cast<uint32_t>(c.MAIN_CALLBACK2)) & ~1u;
    f.sb1 = mem.u32(d.symbols.gSaveBlock1Ptr);
    f.wram = in_wram(f.sb1);
    f.sb2 = mem.u32(d.symbols.gSaveBlock2Ptr);

    Snapshot s;
    s.frame = frame;
    s.window_frame = in_wram(f.sb2) ? (mem.u16(f.sb2 + d.consts.SAVEBLOCK2_OPTIONS) >> 3) & 0x1F : 0;
    s.map_group = f.wram ? mem.u8(f.sb1 + static_cast<uint32_t>(c.SAVEBLOCK1_LOCATION)) : 0;
    s.map_num = f.wram ? mem.u8(f.sb1 + static_cast<uint32_t>(c.SAVEBLOCK1_LOCATION + 1)) : 0;
    s.field_locked = mem.u8(d.symbols.sLockFieldControls) != 0;
    s.script_running = mem.u8(d.symbols.sGlobalScriptContextStatus) != c.CONTEXT_SHUTDOWN;
    s.fading = bit(mem.u16(d.symbols.gPaletteFade + static_cast<uint32_t>(c.PALETTE_FADE_COLOR)), 15);   // active
    f.in_overworld = f.cb2 == d.symbols.CB2_Overworld;
    f.loading_map = is_map_load(d.symbols, f.cb2);
    read_field_view(s, f, prev);
    if (f.field_shown || f.cb2 == d.symbols.BattleMainCB2) read_people(s, f);
    if (f.field_shown) {
        s.marks = read_marks(mem, d, f.sb1);
        s.clouds = read_clouds(mem, d, f.sb1);
    }
    if (f.in_overworld) s.doors = read_doors(mem, d, f.tasks, s, prev);
    read_field_texts(s, f, prev);
    read_menus(s, f);
    StartMenu start = read_start_menu_state(f);
    if (start.open || start.fading || start.chosen) s.menu = read_start_menu(mem, d, f.wram ? f.sb2 : 0);
    if (start.save_dialog && (start.save_step == d.symbols.SaveConfirmInputCallback ||
                              start.save_step == d.symbols.SaveOverwriteInputCallback))
        s.menu =
            read_menu(mem, d, MenuKind::YesNo, true); // DisplayYesNoMenuDefaultYes / WithDefault: no task of its own
    if (start.save_dialog && f.wram && in_wram(f.sb2)) s.save_info = read_save_info(mem, d, f.sb1, f.sb2);
    if (f.cb2 == d.symbols.BattleMainCB2)
        s.battle = BattleInfo{mem.u32(d.symbols.gBattleTypeFlags), mem.u8(d.symbols.gBattleOutcome),
                              mem.u8(d.symbols.gActionSelectionCursor), mem.u8(d.symbols.gMoveSelectionCursor)};
    decide_mode(s, f, start);

    s.map_name = d.map_name(s.map_group, s.map_num);
    s.map_layout_id = mem.u16(d.symbols.gMapHeader + static_cast<uint32_t>(c.MAPHEADER_MAP_LAYOUT_ID));
    for (const auto& t : f.tasks.active()) s.tasks.push_back(t.func);
    s.map_loaded = f.field_shown;
    s.map_shift = read_map_shift(mem, d, prev, f.field_shown, s.map_group, s.map_num);
    s.fade =
        f.battle_intro ? read_battle_intro_fade(d, f.tasks) : read_fade(mem, d, f.in_overworld, f.loading_map, prev);
    return s;
}

void EmeraldReader::read_field_view(Snapshot& s, Frame& f, const Snapshot* prev) const {
    // A battle starting: BattleTransition_StartOnField runs the field on CB2_OverworldBasic and
    // starts Task_BattleTransition. Its steps 0-1 run the intro, which flashes the field grey;
    // step 2 starts the main effect (a wipe, swirl, mugshot...) that ends in black. Through the
    // intro the field still shows as it was, so it counts as the overworld (TRANSITION). So
    // does the main effect, until the battle takes over: the snapshot says how the game's
    // screen reworks the field (field_composite), from its video state against the field as it
    // was last seen untouched (field_reference, taken on every overworld frame). Without that
    // reference (a state loaded mid-transition) it's SCREEN.
    int transition_step = f.cb2 == d.symbols.CB2_OverworldBasic ? f.tasks.step(d.symbols.Task_BattleTransition) : -1;
    f.battle_intro = transition_step == 0 || transition_step == 1;
    int field_palettes = d.consts.FIELD_BG_PALETTES;
    if (f.in_overworld)
        s.field_reference = std::make_shared<FieldReference>(FieldReference::capture(mem, field_palettes));
    else if (prev) s.field_reference = prev->field_reference;
    if (transition_step >= 2 && s.field_reference)
        s.field_composite =
            std::make_shared<FieldComposite>(compose(mem, ScanlineRegisters::read(mem, hblank_writes(mem, d)),
                                                     *s.field_reference, d.consts.FIELD_BGS, field_palettes));
    f.field_shown = f.in_overworld || f.battle_intro || s.field_composite;
}

void EmeraldReader::read_people(Snapshot& s, const Frame& f) const {
    const Constants& c = d.consts;
    for (int slot = 0, n = static_cast<int>(d.sizes.gObjectEvents) / c.OBJECT_EVENT_SIZE; slot < n; slot++)
        if (auto o = read_object(mem, d, slot)) s.objects.push_back(std::move(*o));
    uint32_t pa = d.symbols.gPlayerAvatar;
    int pslot = mem.u8(pa + static_cast<uint32_t>(c.PLAYER_AVATAR_OBJECT_EVENT_ID));
    auto po = std::find_if(s.objects.begin(), s.objects.end(), [&](const ObjectInfo& o) { return o.slot == pslot; });
    if (po == s.objects.end() || !po->is_player) return;
    int flags = mem.u8(pa + static_cast<uint32_t>(c.PLAYER_AVATAR_FLAGS));
    uint32_t ob = d.symbols.gObjectEvents + static_cast<uint32_t>(pslot * c.OBJECT_EVENT_SIZE);
    PlayerInfo p;
    p.x = po->x;
    p.y = po->y;
    p.elevation = po->elevation;
    p.facing = po->facing;
    p.flags = flags;
    p.on_bike = (flags & (c.PLAYER_AVATAR_FLAG_MACH_BIKE | c.PLAYER_AVATAR_FLAG_ACRO_BIKE)) != 0;
    p.surfing = (flags & c.PLAYER_AVATAR_FLAG_SURFING) != 0;
    p.moving = mem.u8(pa + static_cast<uint32_t>(c.PLAYER_AVATAR_TILE_TRANSITION_STATE)) != 0;
    p.turning = mem.u8(pa + static_cast<uint32_t>(c.PLAYER_AVATAR_RUNNING_STATE)) == 1; // TURN_DIRECTION
    p.behavior = mem.u8(ob + static_cast<uint32_t>(c.OBJECT_EVENT_METATILE_BEHAVIOR));
    p.has_running_shoes = f.wram && flag(mem, d, f.sb1, d.consts.FLAG_SYS_B_DASH);
    p.object_slot = pslot;
    p.gender = mem.u8(pa + static_cast<uint32_t>(c.PLAYER_AVATAR_GENDER));
    p.running = (flags & c.PLAYER_AVATAR_FLAG_DASH) != 0;
    s.player = p;
}

void EmeraldReader::read_field_texts(Snapshot& s, const Frame& f, const Snapshot* prev) const {
    if (f.field_shown) s.text = read_text(mem, d);
    if (!f.in_overworld) return;
    if (auto call = read_match_call(mem, d, f.tasks)) s.text = call;
    s.map_popup = read_map_popup(mem, d, f.tasks, prev);
    s.fly = read_fly(mem, d, f.tasks);
    s.field_move_banner = read_field_move_banner(mem, d, f.tasks);
}

void EmeraldReader::read_menus(Snapshot& s, const Frame& f) const {
    if (f.tasks.has(d.symbols.Task_HandleYesNoInput)) s.menu = read_menu(mem, d, MenuKind::YesNo, true);
    if (f.tasks.has(d.symbols.Task_HandleMultichoiceInput)) {
        std::string message;
        s.menu = read_multichoice(mem, d, f.tasks, f.sb1, message);
        if (!message.empty() && s.text) s.text = TextInfo{message, message, false, false};
    }
    // menus of the game's own over the field; the message box under them describes the option
    // under the cursor, printed straight from the ROM rather than through gStringVar4
    if (f.field_shown) {
        auto own = read_pc_storage_menu(mem, d, f.tasks);
        if (!own) own = read_player_pc_menu(mem, d, f.tasks);
        if (own) {
            s.menu = own->first;
            if (!own->second.empty()) s.text = TextInfo{own->second, own->second, false, false};
        }
    }
}

EmeraldReader::StartMenu EmeraldReader::read_start_menu_state(const Frame& f) const {
    StartMenu m;
    if (!f.in_overworld) return m;
    // The start menu: StartMenuTask builds and draws it, a step a frame, then switches to
    // Task_ShowStartMenu. That sets gMenuCallback = HandleStartMenuInput on its first frame
    // (step 0) and from then on runs it: HandleStartMenuInput while the list takes input, an
    // item's callback (such as the save dialog's) once one is chosen. On step 0 gMenuCallback
    // still holds the last menu's callback, so that frame counts as open too.
    m.building = f.tasks.has(d.symbols.StartMenuTask);
    int show_step = f.tasks.step(d.symbols.Task_ShowStartMenu);
    m.task = show_step >= 0;
    uint32_t menu_callback = mem.u32(d.symbols.gMenuCallback) & ~1u;
    m.open = m.task && (show_step == 0 || menu_callback == d.symbols.HandleStartMenuInput);
    // A chosen item: HandleStartMenuInput puts the item's callback in gMenuCallback (and fades
    // out for those with a screen of their own); the menu stays on the GBA screen until that
    // callback runs, a frame later for EXIT, after the fade for the others.
    m.chosen = m.task && !m.open && d.start_menu_callbacks.contains(menu_callback);
    // SAVE: StartMenuSaveCallback (the chosen item) -> SaveStartCallback -> SaveCallback, which
    // runs the dialog's step in sSaveDialogCallback each frame. Its first step,
    // SaveConfirmSaveCallback, takes the start menu down and puts up the info window and the
    // question; the menu stays until then. The dialog is a message box over the field (with a
    // yes/no menu at the questions) until SaveCallback ends: back to the start menu on NO
    // (HandleStartMenuInput), or closing it once the game is saved. (On the start menu's first
    // frame gMenuCallback may still hold SaveCallback from the last save: that's the menu.)
    m.save_step = mem.u32(d.symbols.sSaveDialogCallback) & ~1u;
    bool save_starting =
        m.task && !m.open &&
        (menu_callback == d.symbols.SaveStartCallback ||
         (menu_callback == d.symbols.SaveCallback && m.save_step == d.symbols.SaveConfirmSaveCallback));
    m.save_dialog = m.task && !m.open && menu_callback == d.symbols.SaveCallback && !save_starting;
    m.chosen |= save_starting;
    // back from a screen it opened (bag, party...), the start menu is drawn as the field fades
    // in, and takes input once the fade is done (TRANSITION until then)
    m.fading = f.tasks.has(d.symbols.Task_WaitForFadeShowStartMenu);
    return m;
}

void EmeraldReader::decide_mode(Snapshot& s, const Frame& f, const StartMenu& start) const {
    s.screen = d.code_name(f.cb2);
    if (f.in_overworld) {
        if (start.open) {
            s.mode = Mode::Menu;
            s.screen = "start_menu";
        } else if (start.fading || start.chosen) {
            s.mode = Mode::Transition;
            s.screen = "start_menu";
        } else if (start.save_dialog) {
            s.mode = Mode::Script;
            s.screen = "save";
        } else if (s.fading) s.mode = Mode::Transition;
        else if (start.task) {
            s.mode = Mode::Screen;
            s.screen = "start_menu";
        } else if (start.building) {
            s.mode = Mode::Transition;
            s.screen = "start_menu";
        } else if (!s.field_locked) s.mode = s.player && s.player->on_bike ? Mode::Direct : Mode::Overworld;
        else if (s.script_running || s.text || s.menu) s.mode = Mode::Script;
        else s.mode = Mode::Transition;
    } else if (f.loading_map || f.battle_intro || s.field_composite) s.mode = Mode::Transition;
    else s.mode = Mode::Screen;
}

} // namespace emerald
