// A semantic snapshot of Emerald's state, read from memory once per frame. Struct offsets
// come from the pokeemerald decomp. Coordinates are map coordinates (as in the decomp's
// map.json), not +7 buffer coords.
#pragma once

#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "data.hpp"
#include "gba_video.hpp"
#include "memory.hpp"

namespace emerald {

/// Who may act, and which intents make sense. Exactly one per frame.
enum class Mode : int {
    Overworld,   // player has control (moves with raw input); face/interact accepted
    Script,      // dialogue or cutscene; only text/menu intents accepted
    Menu,        // a menu over the frozen overworld (the start menu); choose accepted
    Direct,      // bikes etc.: raw d-pad passthrough, client mirrors
    Screen,      // battle, menus, title...: show the GBA screen, raw buttons
    Transition,  // warps, fades, map loads: nothing accepted, wait
};

constexpr auto names(Tag<Mode>) { return std::array{"overworld", "script", "menu", "direct", "screen", "transition"}; }

/// A plant that grows where it stands (a berry tree), as the game draws it now.
struct PlantInfo {
    std::string kind;    // "oran": which plant. Several berries can grow on the same one.
    std::string stage;   // "planted", "sprouted", "taller", "flowering" or "berries"
    bool operator==(const PlantInfo&) const = default;
};

struct ObjectInfo {
    int slot = 0, local_id = 0, gfx_id = 0;
    std::string gfx;
    int x = 0, y = 0, prev_x = 0, prev_y = 0, elevation = 0;
    /// The elevation it was last at that wasn't a way between two (stairs, 0): the level the
    /// game draws it at. On a tile of two levels (a bridge people also pass under) both stay
    /// what they were before it, so this says whether it's on the bridge or below.
    int level = 0;
    Dir facing = Dir::None, movement_dir = Dir::None;
    int movement_type = 0, trainer_type = 0;
    bool moving = false, invisible = false, offscreen = false, is_player = false;
    bool jumping = false;   // mid ledge jump (see read_object)
    /// Mid jump of one tile, as high as a ledge jump: onto the Pokémon the player surfs on, or off it.
    bool mounting = false;
    /// Hidden in the ground (a heap of ash) up to the top of the head, until they jump out of it.
    bool buried = false;
    bool unearthed = false;   // out of the ground they were buried in
    /// How many frames the step under way takes (from its movement action: 16 walking, 8
    /// running, 4 at a Mach Bike's top speed...), or 0 when it isn't taking a step.
    int step_frames = 0;
    /// The icon over their head, while the game shows one.
    Emote emote = Emote::None;
    std::optional<PlantInfo> plant;
};

struct PlayerInfo {
    int x = 0, y = 0, elevation = 0;
    Dir facing = Dir::None;
    int flags = 0;
    bool on_bike = false, surfing = false;
    bool moving = false;   // mid-step between tiles (tileTransitionState != 0)
    bool turning = false;  // turning in place (runningState == TURN_DIRECTION)
    int behavior = 0;      // metatile behavior under the player
    bool has_running_shoes = false;
    int object_slot = 0;
    int gender = 0;         // gPlayerAvatar.gender: 0 = MALE (Brendan), 1 = FEMALE (May)
    bool running = false;   // the step in progress (or the last one) is a run, not a walk
};

/// A field message: `full` is the whole message, `shown` what the game has printed of it so
/// far (pages separated by a blank line, scrolled lines by a newline). `waiting`: the printer
/// stopped for A/B at a page or scroll prompt.
/// Which window the game shows a field message in: the field's message box, or a phone call
/// over the field (in Emerald the PokéNav's Match Call window).
enum class TextKind : int { Message, Call };

struct TextInfo {
    std::string full, shown;
    bool printing = false, waiting = false;
    TextKind kind = TextKind::Message;

    /// What the message box holds now: the last `lines` lines of the page being printed. Gen 3
    /// field message boxes hold two lines; a scroll prompt pushes the top one out. While
    /// waiting at a prompt, the page before it.
    std::string box(int lines = 2) const { return text_box(shown, waiting, lines); }
    static std::string text_box(const std::string& shown, bool waiting, int lines);
};

/// The kinds of menu every Pokémon game has, and the game's own menus (Game: which one is
/// MenuInfo::id).
enum class MenuKind : int { YesNo, Multichoice, Start, Game };
constexpr auto names(Tag<MenuKind>) { return std::array{"yesno", "multichoice", "start", "game"}; }

/// An open menu: its kind, and for a menu of the game's own its id (in Emerald "pc_storage",
/// "player_pc", "item_storage"); the cursor runs from min to max. Items are the options' labels
/// where the bridge knows them. Where the game drew the menu's window, its inside in 8-pixel
/// tiles of the 30x20 screen (left and top are -1 where unknown).
struct MenuInfo {
    MenuKind kind = MenuKind::Multichoice;
    std::string id;
    int cursor = 0, min = 0, max = 0;
    std::vector<std::string> items;
    int left = -1, top = -1, width = 0, height = 0;
};
/// The menu's name in events: "yesno", "multichoice", "start", or a game menu's id.
std::string menu_name(const MenuInfo& m);

struct SaveInfoRow {
    std::string label, value;
};

/// The info window a save dialog shows next to its question.
struct SaveInfo {
    std::string location;
    std::vector<SaveInfoRow> rows;
    int gender = 0;
};

/// The map name pop-up: the location's name, which the game slides in at the top left when the
/// player enters a map that shows it, holds for two seconds and slides back out.
struct MapPopup {
    std::string name;
    /// Its look, by name (Emerald: wood, marble, stone, brick, underwater, stone2).
    std::string theme;
    /// How much of it is on screen, from 0 (hidden above the top edge) to 1.
    float shown = 0;
};

/// Fly's animation on the field: the player calls a bird, rides it off the screen, and after
/// the warp rides it in and lands.
struct Fly {
    /// "out" (taking off, before the warp) or "in" (landing, after it).
    std::string phase;
    /// The game's own step (Emerald: Task_FlyOut's and Task_FlyIn's states, such as
    /// "bird_swoop_down" or "jump_off_bird").
    std::string step;
    /// Whether the bird is out, and where it is: in tiles from the middle of the player's tile
    /// as the GBA screen shows it (x east, y south), so off the screen past about 8 tiles.
    bool bird = false;
    float bird_x = 0, bird_y = 0;
    /// The player rides the bird (drawn on it, wherever it is).
    bool rider = false;
};

/// The Pokémon the player surfs on. It is there from when the player jumps onto it until they have
/// landed ashore. The game draws the same one whichever Pokémon knows the move.
struct SurfMount {
    /// The tile it floats on (map coordinates). While ridden it goes where the player goes.
    float x = 0, y = 0;
    Dir facing = Dir::None;
    bool ridden = false;   // the player sits on it (not still jumping on, or off already)
    /// It bobs: how far above its lowest it is, in tiles, and how much that changes each frame.
    float rise = 0, rise_speed = 0;
};

/// The banner a field move (Fly, Surf, Cut...) shows the Pokémon using it in: a band across
/// the GBA screen with streaks, the Pokémon sliding through it. Views show the GBA's own
/// pixels for it, the rectangle of the screen it covers (GBA pixels, right and bottom
/// exclusive).
struct FieldMoveBanner {
    int left = 0, top = 0, right = 0, bottom = 0;
    /// The Pokémon (its species number in the game).
    int species = 0;
};

/// A mark someone left on the ground or the water (MarkKind): footprints or tire tracks on
/// sand, which the game keeps for about a second, or a ripple spreading on calm water. The game
/// draws each as a sprite; the reader finds them by their sprite templates.
struct GroundMark {
    MarkKind kind = MarkKind::Footprints;
    /// Where it lies, in tiles (map coordinates), as objects' tiles are: (3, 4) is the middle of
    /// tile (3, 4). Footprints and tire tracks lie on the tile the walker left; a ripple at the
    /// feet of whoever made it.
    float x = 0, y = 0;
    /// Footprints: the way the walker went.
    Dir dir = Dir::None;
    /// Tire tracks: the two edges of the tile the track joins (north and south for a straight
    /// track going either way, south and east for a turn between them).
    Dir edge_a = Dir::None, edge_b = Dir::None;
    /// Ripples: which of its pictures the game shows now, from 0. Emerald's ripple doesn't
    /// spread: it bubbles in place, a small ring growing to a tile's width twice over.
    int picture = 0;
    /// The picture after it (-1 after the last), and how many frames of the current picture's
    /// `picture_frames` have gone, for a view that blends one into the next.
    int next_picture = -1, picture_age = 0, picture_frames = 1;
    /// How many frames ago the game made it, and how many it lasts in all. Tracks flicker out
    /// from `fade_from` (the game blinks them).
    int age = 0, life = 0, fade_from = 0;
};

/// A burst of water, dust, leaves... (EffectKind) that the game draws as a sprite, for as long as it does.
struct FieldEffect {
    EffectKind kind = EffectKind::Ash;
    int sprite = 0;   // which of the game's sprites it is: another one may take its place later
    /// The place it bursts from, in tiles (map coordinates), as objects' tiles are: the middle of a tile, or
    /// between two at the feet of someone on the way.
    float x = 0, y = 0;
    /// Which step of its animation it is at, from 0. A splash round someone wading starts over as long as they do.
    int step = 0;
};

/// The clouds the game mirrors in still water in some weather, drifting over the map. Each comes
/// round again every `repeat_x` tiles across and `repeat_y` down, so there is one over water
/// anywhere.
struct CloudReflections {
    /// The middle of a cloud in tiles (map coordinates), as GroundMark's: the copy of it nearest
    /// the map's north west corner.
    struct Cloud {
        float x = 0, y = 0;
    };
    std::vector<Cloud> clouds;   // in the order the game made them
    float repeat_x = 1, repeat_y = 1;
    float speed = 0;     // tiles a frame, west negative
    float opacity = 0;   // 0 to 1: how much of a cloud's colour covers the water's
};

/// The weather on the field, as far as it has come in: the game fades it in and out itself.
struct Weather {
    WeatherKind kind = WeatherKind::None;
    /// How many drops fall, of the heaviest rain's.
    float rain = 0;
    /// How far the ash, sand, fog or the water's haze has come in, from 0 to 1.
    float haze = 0;
    /// How the game has coloured the field for it, each from 0 to 1: rain's dark (Shade has it too),
    /// a lightning bolt's light, and a drought's glare.
    float dark = 0, flash = 0, glare = 0;
};

/// A door the game has open, or is opening or closing: the player's as they walk through it, or
/// one a script opens for someone.
struct Door {
    int x = 0, y = 0;   // its tile (the one walked into)
    /// How far open it is, from 0 (closed) to 1.
    float open = 0;
    /// How much `open` changes each frame: above 0 opening, below 0 closing, 0 standing open.
    float speed = 0;
};

struct BattleInfo {
    uint32_t type_flags = 0;
    int outcome = 0, action_cursor = 0, move_cursor = 0;
};

/// How map coordinates moved when the map changed by a connection: new = old + (dx, dy).
struct MapShift {
    int dx = 0, dy = 0;
};

struct Snapshot {
    uint32_t frame = 0;
    Mode mode = Mode::Screen;
    std::string screen;
    int map_group = 0, map_num = 0;
    std::string map_name;
    std::optional<PlayerInfo> player;
    std::vector<ObjectInfo> objects;
    std::optional<TextInfo> text;
    std::optional<MenuInfo> menu;
    std::optional<BattleInfo> battle;
    bool field_locked = false, script_running = false, fading = false;
    int map_layout_id = 0;
    /// The functions of the game's active tasks (addresses; Data::code_name names them), for debugging.
    std::vector<uint32_t> tasks;
    /// The overworld is loaded and running (or a battle's transition still shows the field):
    /// the map buffer and the objects belong to map_group/map_num.
    bool map_loaded = false;
    /// Set on the frame the player walked across a map connection into another map.
    std::optional<MapShift> map_shift;
    /// The game's screen fade, for views to mirror over their own picture.
    ScreenFade fade;
    /// The window frame the player chose in the options menu, from 0.
    int window_frame = 0;
    /// The save dialog's info window, while it's shown.
    std::optional<SaveInfo> save_info;
    /// The map name pop-up, while any of it is on screen.
    std::optional<MapPopup> map_popup;
    std::optional<Fly> fly;
    std::optional<SurfMount> surf_mount;
    /// Footprints, tire tracks and ripples on the field.
    std::vector<GroundMark> marks;
    std::vector<FieldEffect> effects;
    CloudReflections clouds;
    Weather weather;
    /// The doors that aren't closed.
    std::vector<Door> doors;
    std::optional<FieldMoveBanner> field_move_banner;
    /// While the game reworks the field's picture (a battle transition's main effect).
    std::shared_ptr<const FieldComposite> field_composite;
    /// The field as the reader last saw it untouched; carried from snapshot to snapshot.
    std::shared_ptr<const FieldReference> field_reference;
};

/// Whether the game had finished its work for the frame when the frame ended (gMain.intrCheck).
bool frame_finished(Memory& mem, const Data& d);

/// Whether the dialogue frame is on BG0.
bool dialogue_frame_shown(Memory& mem, const Data& d);

/// The snapshot of the game now (EmeraldReader, emerald_reader.hpp). `prev`, the previous snapshot if the game ran on from it,
/// is needed for what describes a change (map_shift) and what carries over.
Snapshot read_snapshot(Memory& mem, const Data& d, uint32_t frame = 0, const Snapshot* prev = nullptr);

} // namespace emerald
