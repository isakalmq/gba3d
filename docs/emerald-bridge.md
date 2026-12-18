# Emerald bridge: snapshots up, intents down

The bridge (`native/`, C++20, a static library the Godot client links) is specific to Pokémon Emerald (US) and works from the
game's *meaning* rather than its pixels: where the player and NPCs are, which map you're on,
whether a dialogue or a battle is running. The goal is a client, eventually 3D, that
draws its own world and drives the real game underneath it.

## The contract

The GBA is the only source of truth. The client never stores game state, only
presentation state (camera, interpolation, its own UI). If they disagree, the client
snaps to the GBA.

| Direction | What | Shape |
|---|---|---|
| client → GBA | **Raw input**: the player moving and pressing buttons, as on a GBA | `raw_keys` (held every frame) |
| client → GBA | **Intents**: actions the client wants carried out | `Face(dir)`, `Interact(localId)` / `InteractAt(x, y)`, `AdvanceText()`, `Choose(i)`, `Press(buttons)` |
| GBA → client | **Snapshot**: what is true now | map, player, 16 NPCs, mode, text, menu, battle cursors, whether the map is loaded, the screen fade, plus each intent's status |

Events (`EventKind`: `map_changed`, `text_opened`, `battle_started`, … as `event_name` writes them) aren't sent. They're
derived by comparing consecutive snapshots (`native/src/events.cpp`), so none can be lost
or arrive out of order.

## Ledge jumps

A ledge jump takes 32 frames, but the game doesn't move the jumper's coordinates two tiles at
once: they move onto the ledge tile when the jump starts and on to the landing tile halfway
through (`InitJump`, `UpdateJumpAnim`). By the coordinates alone it looks like two steps, so
an object also reports `jumping` while its movement action (`movementActionId`) is a two-tile
jump (`MOVEMENT_ACTION_JUMP_2_*`, read from `bpee.json`'s `movement_actions`).

## Changing maps

The map changes in two ways, and the snapshot says which:

- **Walking across a connection** (Littleroot to Route 101): the game loads the next map
  in the middle of a step and renumbers every coordinate. The snapshot of that frame has
  `map_shift` (from `gCamera`): add it to a position on the old map to get the same place on
  the new one, so a view can carry a step on instead of jumping. `map_changed` says
  `via=connection` with `dx`/`dy`.
- **Warps** (doors, stairs, mats, flying): the screen fades out, the snapshot's map id
  changes, then the map loads over several frames (`TRANSITION`) and fades back in.
  `map_loaded` is false from the map id change until the new map runs, so in between the
  objects and the grid are not the new map's yet; once it's true they are, even while the
  game is still fading in with controls locked. `map_changed` says `via=warp`.

- **Battles** start on the field: `BattleTransition_StartOnField` switches `callback2` to
  `CB2_OverworldBasic` and starts `Task_BattleTransition`. Its intro (task steps 0-1,
  `Task_BattleTransition_Intro`) flashes the field grey three times. Through the intro the
  snapshot still describes the field (`TRANSITION`, `map_loaded` true), with the flash as
  `fade`, so the client keeps its own view. From step 2 the main effect (a wipe, swirl,
  mugshot…) blacks the screen out, and the field still counts as shown until the battle
  takes over: `field_composite` says how the game's screen shows the field, pixel by pixel
  (see below). Without a reference to compare with (a state loaded mid-transition) the mode
  is `SCREEN`.

### The game's screen over the field (`field_composite`)

The transitions rework the field's picture with the GBA's video hardware, and all of them
with the same few tricks, so the bridge doesn't model each transition: it models the
hardware (`native/src/gba_video.cpp`, no Emerald knowledge) and the game layer only says which layers are
the field (BG1-3, palettes 0-12: `FIELD_BGS`, `FIELD_BG_PALETTES`) and what its HBlank
interrupt writes. On every overworld frame the reader keeps a `FieldReference`: the field
backgrounds' scroll, the field's background palettes and the sprite tiles on screen. During
a main effect it reads, line by line, the video registers each line was drawn with
(`ScanlineRegisters`): the I/O registers as the frame left them (mGBA's own register array, which the host exposes as `gh_io`, keeps what
was written), with what HBlank DMA (read from the DMA registers) and the HBlank handler
(`gMain.hblankCallback`: the transitions' `HBlankCB_*`, from `gScanlineEffectRegBuffers[1]`
or `sTransitionData`) wrote after the line before. Then, per pixel, it works out the topmost
layer through the windows and priorities (`compose()` in `gba_video.hpp`):

- the field: where its picture comes from (the line's scroll against the reference, so lines
  that slide, wave or ripple move it; in mosaic blocks for Blur), and its brightness from
  `BLDCNT`/`BLDY` (White Bars);
- BG0 graphics (decoded from VRAM: the Pokéball, grid squares, mugshot banners, the
  legendary and Frontier patterns) or a sprite the field didn't have (the Pokéball trail, the
  mugshot trainer and player): the game's own pixel there, or its colour blended over the
  field with `BLDALPHA`;
- nothing (outside every window, the backdrop): the game's own pixel, usually black.

`field_fade` is how far the field's palettes have been faded since the reference, and to what
(a least-squares fit of every colour, for `FadeScreenBlack`, `BlendPalettes` and the like).
Each line gets the registers the HBlank before it wrote, as mGBA draws it.

`fade` is the game's screen fade (how far `gPaletteFade` has blended the screen toward its
colour, fully faded while a map loads, and a battle intro's grey flash), for views to
mirror over their own picture.
Objects the game hides (the player in a doorway) have `invisible` set.
An object partway through a step has `step_frames`, how many frames that step takes: the
length of the movement action it is running (`gObjectEvents[i].movementActionId`), from the
game's per-action step speeds (`step_frames` in `bpee.json`; 16 walking, 8 running, 4 on the
Mach Bike at full speed, 2 sliding on ice, 32 for a ledge jump). It is 0 standing.

## The loop

`Host::step()` (`native/src/host.cpp`) runs exactly one GBA frame, synchronously,
inside the client's process:

```
keys = controller.step(last_snapshot) | raw_keys         # intent -> buttons, plus direct input
core.set_keys(keys); core.run_frame()                     # libmgba, in-process
snapshot = EmeraldReader(core).read()                     # via pokeemerald symbols
events = diff(previous, snapshot)
```

`EmeraldReader` (`native/src/emerald_reader.cpp`) reads the game's task table once a frame
and then each concern in turn (the field and its people, texts, menus, the start menu and
save dialog), before it decides the mode.

The emulator is libmgba behind a small C API (`host/gbahost.c`), built into the bridge's
library; the bridge's `MgbaCore` reads memory straight from mGBA's own buffers. The
loop has no sockets, threads or dropped frames, and both sides always agree on which
frame it is. To hold the game, e.g. while a 3D door animation finishes, the client
simply doesn't call `step()`.

A frame ends when the GBA reaches VBlank, not when the game finishes its work. Usually
the game is long done and waiting, but some work runs over: loading the next map when the
player walks across a connection leaves memory half updated at the end of the frame (the
new map named, the objects not moved yet, the map buffer half copied). So the host only
reads frames the game finished: Emerald's `WaitForVBlank` clears the VBlank bit of
`gMain.intrCheck` and spins until the VBlank interrupt sets it, and the frame ends before
that interrupt is handled, so a set bit means the game was still busy. On such a frame the
last snapshot stands (with the new frame number). After 30 unfinished frames in a row the
host reads anyway, so a game that never looks finished can't freeze the client.
`native/tests/core_tests.cpp` checks the mGBA timing this relies on with a tiny hand-assembled ROM.

### Errors are values

Nothing between a frame and its snapshot throws, because the web build can't catch C++
exceptions (a throw aborts the page; [web.md](web.md)). A read the memory can't serve (an
address outside the regions it has) gives zeros and is kept as `Memory::error()`; the host
checks it once a frame, drops a snapshot read with a failed read in it, and stops: every
later `step()` returns the last good snapshot with `FrameResult::error` set, and
`Host::error()` says why. The same goes for starting: the wrong game (the ROM's game code
against the data's), or a memory region mGBA lacks, is `Host::error()` before the first
frame. `Host::reset()` after loading a savestate returns the error, if the state can't be read.
The client shows the error and stops stepping. `gh_open` returns NULL (a missing ROM, a save
it can't open), and the client's own file reading (savestates, window styles, room files)
returns errors too.

The parsers of the compiled-in game data (`Data::parse`, `Heights`, `Tiles`, `ObjectMap`) and
the name lookups (`Data::symbol`, `constant`...) still throw on what they can't read, but
only ever run on the data built into the library, which `make test` parses; the code that
runs each frame reads the fields resolved at startup (`Data::symbols`, `sizes`, `consts`).

## Modes

Every snapshot has exactly one mode. It decides which intents are accepted, and a
mode change ends any intent that can't continue:

| Mode | When (from memory) | Accepted |
|---|---|---|
| `OVERWORLD` | `gMain.callback2 == CB2_Overworld`, field controls unlocked, on foot or surfing | `face`, `interact` |
| `SCRIPT` | field controls locked and a script, message box or yes/no/multichoice menu is active; the start menu's save dialog | `advance_text`, `choose` |
| `DIRECT` | on the Mach or Acro bike | raw input only (client mirrors) |
| `MENU` | the start menu's list is open over the overworld (`Task_ShowStartMenu` running `HandleStartMenuInput`, or on its first step, which sets it); while `StartMenuTask` builds the menu it's `TRANSITION` | `choose` |
| `SCREEN` | battle, bag, title, intro… (any other `callback2`) | raw input only; show the GBA screen |
| `TRANSITION` | palette fade, a battle transition's intro, map load (`CB2_LoadMap` → `CB2_DoChangeMap` → `CB2_LoadMap2`, `CB2_ChangeMapMain` for cave warps, and the `CB2_ReturnToField*` callbacks that rebuild the field after the bag, party and other screens), locked with nothing running | nothing; wait |

`Press()` and raw input work in every mode. The player is moved with raw input (the
d-pad, B to run), never by the bridge. Raw input in `OVERWORLD` cancels the running
intent and the ones queued behind it (`aborted: user_input`).

## Dialogue text

`Snapshot::text` is the field message box (window 0's text printer reading `gStringVar4`):
`full` is the whole message, `shown` what has been printed so far, so it grows a character
at a time as the game prints. Page prompts (`\p`) decode as a blank line and scroll prompts
(`\l`) as a newline. A keypad icon (`F8 xx`, such as the A button in "{A_BUTTON}NEXT") decodes
as its name in braces, `{A_BUTTON}`, from `keypad_icons` in `bpee.json`; the client draws it
as a button. `waiting` is set while the printer stops for A/B at a prompt
(`RENDER_STATE_WAIT`, `_CLEAR` or `_SCROLL_START`), when the game shows its down arrow.
`TextInfo::box()` is what the message box holds at that moment: the last two lines of the
current page, which is what a client draws in place of the GBA's box.

The text stays in the snapshot for as long as the box is on the GBA screen, not just while
it prints. Emerald sets `sFieldMessageBoxMode` back to hidden the moment printing ends
(`waitmessage` waits for that), but the box and its frame stay up until the script runs
`release`, `releaseall` or `closemessage`. So the bridge also counts the box as open while
its frame is drawn: the frame's top-left tile (`DLG_FRAME_CORNER_X/Y`) in BG0's tilemap
buffer (`sGpuBgConfigs2[0].tilemap`) is one of the dialogue frame's tiles
(`DLG_FRAME_TILE_FIRST`..`_END`). Without this the client's box vanished while the game's
box still waited for A.

A call on the PokéNav (`ExecuteMatchCall`, `src/match_call.c`) isn't in the message box: its
window slides up from the bottom (step 3), prints "………………" and a page prompt
(`sText_PokenavCallEllipsis`, step 4), then the caller's message from `gStringVar4` (step 5),
waits for A or B and slides away. Both texts print in the call's own window (`tWindowId`,
data[2]), so the bridge reads them through that window's text printer. Through steps 3-5
`Snapshot::text` is the call, with `kind` `TextKind::Call` (otherwise `Message`), and the mode is `SCRIPT`,
so `advance_text` works on it.

`Snapshot::window_frame` is the window frame the player chose in the options (0-based; in
Emerald `optionsWindowFrameType`, "Type 1" to "Type 20", from `gSaveBlock2Ptr`). The client
styles its windows with it.

## Map name pop-up

`Snapshot::map_popup` is the location's name the game slides in at the top left on entering a
map whose header shows it (`Task_MapNamePopUpWindow`, `src/map_name_popup.c`): the region
map section's name (`gMapHeader.regionMapSectionId`, the data's `map_sections`), its theme
(the data's `map_popup_themes`, from `sMapSectionToThemeId`) and `shown`, from 0 (above the
screen) to 1, from the task's `tYOffset` (40 pixels off, 2 a frame). It's there from the frame
the window is printed until it has slid back out; a pop-up keeps the name it was printed with
while it's hurried out for the next one. The Battle Pyramid's floor names and a secret base's
owner aren't read: those show the section's name.

## Fly

`Snapshot::fly` is there while Fly's animation plays on the field (`src/field_effect.c`):
`phase` "out" while `Task_FlyOut` runs (the Pokémon shown, the bird out of its ball, the
player getting on and flying off) and "in" after the warp while `Task_FlyIn` runs (flying
in, jumping off, the bird going back), `step` the task's own state by name (the data's
`fly_out_steps` and `fly_in_steps`, from `sFlyOutFieldEffectFuncs` and
`sFlyInFieldEffectFuncs`), and the bird: whether it's out (`bird`, from its sprite in
`gSprites` while the task has one and it isn't hidden), where it is on the GBA screen as
tiles from the middle of the player's tile (`bird_x` east, `bird_y` south; the player's tile
is centred at (120, 72), `PLAYER_SCREEN_X`/`_Y`), and `rider`, whether the player is on it
(`SpriteCB_FlyBirdSwoopDown` carrying the player's sprite). The player object stays on its
tile throughout. The mode is `TRANSITION` all along. Emerald draws one bird whatever
Pokémon knows the move, so the snapshot has no species.

## Field move banner

`Snapshot::field_move_banner` is the banner a field move (Fly, Surf, Cut...) shows the Pokémon
using it in (`FldEff_FieldMoveShowMon`, `src/field_effect.c`), while it's on screen: the
rectangle of the GBA screen it covers (pixels, right and bottom exclusive) and the Pokémon's
species number. Outdoors (`Task_FieldMoveShowMonOutdoors`) the banner is window 0, read from
`WIN0H`/`WIN0V` as the game last wrote them from the step that grows it from the right edge
to the one that closes it to the middle (before, the window still has the field's; after,
it's opened to the whole screen). Indoors (`Task_FieldMoveShowMonIndoors`) the banner slides
across the band from a quarter to three quarters of the screen's height on BG0, so it's
that whole band; the indoor banner isn't covered by a test yet. Views draw the GBA's own
pixels there rather than a picture of their own, so the streaks and the Pokémon's sprite are
the game's.

## Menus

`Snapshot::menu` is the open menu: its `kind` (`MenuKind::YesNo`, `Multichoice`, `Start`, the
menus every Pokémon game has, or `Game`, one of the game's own menus, which `id` names:
`pc_storage`, `player_pc`, `item_storage`), the cursor and its range, and
`Items`, the options' labels where the bridge knows them. Yes/no labels come from the data
(`gText_YesNo`).

Multichoices and the PC's menus list `MenuAction`s (a label's address, then a callback) in
the ROM, so the bridge reads their labels from there (with `{PLAYER}` put in), and their
window from `gWindows` (`left`, `top`, `width`, `height`: the inside, in 8-pixel tiles):

- a script's multichoice: `sMultichoiceLists[tMultichoiceId]` (`Task_HandleMultichoiceInput`'s
  data[7], its window in data[6]). The PC's (`MULTI_PC`) is filled by `CreatePCMultichoice`
  instead: SOMEONE'S PC (LANETTE'S once met), the player's PC, HALL OF FAME once the game is
  clear, LOG OFF. That function writes the player's PC's name into `gStringVar4`, so the
  snapshot's text is the question the script printed, `gText_WhichPCShouldBeAccessed`.
- the Pokémon Storage System's menu (`Task_PCMainMenu` at its input step, `sMainMenuTexts`),
  the player's PC (`PlayerPCProcessMenuInput`: `sPlayerPCMenuActions` in the order of
  `sTopMenuOptionOrder`) and its item storage (`ItemStorageMenuProcessInput`,
  `sItemStorage_MenuActions`). The storage system and item storage describe the option under
  the cursor in the message box, printed from the ROM rather than through `gStringVar4`, so
  the snapshot's text is that description (`sMainMenuTexts[i].desc`,
  `sItemStorage_OptionDescriptions`), or the storage system's "party full" or "just one
  Pokémon" message.

The cursor of all of these is `sMenu`'s. The start menu's items are the action ids the game built
(`sCurrentStartMenuActions`, `sNumStartMenuActions` of them), labelled from the data
(`start_menu_actions`, from `sStartMenuItems` and `src/strings.c`), with `{PLAYER}` replaced by
the player's name from the save; its cursor is `sStartMenuCursorPos`, which the game keeps
between openings. Choosing an item puts its callback in `gMenuCallback` (the callbacks are in
the data too, `start_menu_callbacks`), and the menu stays on the GBA screen until that runs:
a frame later for EXIT, after the fade-out for items with a screen of their own. The snapshot
keeps the menu through that (`TRANSITION`), so it doesn't vanish early. The other screens
are full screens of their own, except SAVE's dialog.

The save dialog is a message box over the field. `gMenuCallback` goes
`StartMenuSaveCallback` → `SaveStartCallback` → `SaveCallback`, which runs the dialog's
current step from `sSaveDialogCallback`. The first step (`SaveConfirmSaveCallback`) takes the
start menu down and shows the question, so the snapshot keeps the menu (`TRANSITION`) until
then. From there the mode is `SCRIPT` with `screen` "save": `text` is the message (in
`gStringVar4`, printer 0), and at the questions (`SaveConfirmInputCallback`,
`SaveOverwriteInputCallback`) `menu` is a yes/no menu read from `sMenu` (it has no task of
its own). `Snapshot::save_info` is the info window beside it (`ShowSaveInfoWindow`): the region
map section's name (`gMapHeader.regionMapSectionId`, names in the data's `map_sections`),
then label/value rows: the player's name, the badge flags set, the Pokédex's caught count
once the player has one (Hoenn order from the data's `hoenn_dex`, national once it's
enabled), and the play time. NO goes back to the start menu (`MENU`); after saving, the
menu closes.

Coming back from such a screen, the game rebuilds the field (`CB2_ReturnToFieldWithOpenMenu`,
`TRANSITION`), redraws the menu, and fades in with it already open
(`Task_WaitForFadeShowStartMenu`). The snapshot carries the start menu through that fade-in
(mode `TRANSITION`, `MenuInfo::kind` "start"), so a client can draw it under the fade and it
doesn't blink out and back in once the fade ends.

## Intents and how they end

Each intent ends `done` or `aborted` with a reason:

- `Interact(localId)` / `InteractAt(x, y)`: for a target next to the player. Turns to
  it and presses A; `done: started:script` once the game reacts. It never walks:
  `aborted: not_adjacent` if the target isn't on a neighbouring tile.
- `Face(dir)` turns in place without stepping.
- `AdvanceText(untilClosed: false)` presses A once. With `untilClosed: true` it keeps
  going, but stops when a menu appears so it never answers one by accident.
- `Choose(i)` moves the yes/no, multichoice or start menu cursor and confirms;
  `Choose(-1)` presses B (which also closes the start menu).
- `Press(buttons, frames)` holds buttons for a number of frames.

Other reasons: `script`, `screen:BattleMainCB2`, `transition` (the game took control),
`replaced` (a newer intent), `user_input` (raw input), `nothing_happened`.

## Map grid

`native/src/map_grid.cpp` reads `gBackupMapLayout` every frame the map is loaded: the current
map plus a 7-tile margin that holds the connected maps. For each tile it gives the collision bits,
elevation and metatile behavior (grass, water, ledge, door…), which the views use to
build their world. Runtime changes (opened doors, cut trees, `setmetatile`) are always
current, and `Host::grid_version()` changes whenever the grid does. It also carries
the layout's border block (what the game draws outside the map) and the primary
and secondary tilesets, which `native/src/objects.cpp` uses to find the objects drawn into the
metatiles (trees, flower beds, signs, buildings: data, see [objects.md](objects.md)), and
`native/src/map_features.cpp` finds tall grass by its behavior. `native/src/ledges.cpp` finds ledges from the jump behaviors
alone: which way each ledge tile drops, and which piece of the ridge it is (a straight
run, an end, an outer or inner corner).

`GridReader::load(rom, group, num)` builds the same grid for any map without running the
game: from the ROM's map data (`RomImage` is a cartridge image on its own), the map's
layout in the middle of the buffer and its connected maps' edges around it, as
`InitMapLayoutData` lays them out. It is only for drawing maps offline (the map viewer's 3D
renders); what map scripts change after loading isn't there. A real-ROM test checks it
against the buffer the game built.

`GridReader::widen(rom, live, group, num, depth)` is the live grid with `depth` more tiles on
every side (`MapGrid::offset` says where map coordinates start), where the connected maps,
and the maps connected to those, carry on from the ROM past the buffer's 7 tiles. Inside the
buffer it is the buffer; `Heights` reads across two connections in the same way. The host
keeps one alongside the live grid: a view asks for a margin with `Host::set_grid_margin`
and reads `Host::wide_grid()`, replaced together with `grid()` (same `grid_version`), so
views never read the ROM themselves. The 3D view draws it, so crossing a connection doesn't
change what's around the player.

## Data

`native/data/bpee.json` is generated by `tools/gen_emerald_data.py` from the pret
decomp and the `pokeemerald.sym` that pret publishes on its `symbols` branch. It holds
only addresses, enum values, map and object names, and the text encoding. Struct
offsets used by the reader are written next to each read, with the decomp struct they
come from.

Every symbol and constant the reader uses is listed in `EMERALD_SYMBOLS` and
`EMERALD_CONSTANTS` (`native/src/data.hpp`) and resolved once, into `Data::symbols` and
`Data::consts`, when the data is parsed. Data that lacks one fails to parse, naming
everything missing, so a regenerated `bpee.json` that drops a symbol only needed in a rare
path (a battle transition, the save dialog) fails at startup instead of mid-game. A new
read adds its name to the list (and to `SYMBOLS` or `CONSTANTS` in the generator).

`native/data/heights_bpee.json` holds every outdoor tile's height, solved ahead of time by
`tools/heights/export.py` from the decomp and the height roles
([height-solver.md](height-solver.md)). `emerald::Heights` (`heights.hpp`) parses it and
answers how high a tile stands, reading across map connections past a map's edge.

## What has been verified, and what hasn't

Verified here:

- The in-process core (libmgba via `host/gbahost.c`) was checked on a homebrew test
  ROM during development: stepping, memory reads and savestates, and a renderer-based
  check matched mGBA's framebuffer exactly on 122/122 frames.
- The mGBA timing the unfinished-frame check relies on, and I/O registers reading as
  written (`core_tests.cpp`, on hand-assembled ROMs).
- The GBA screen model on hand-made video states (`gba_video_tests.cpp`), and ledge shapes
  on hand-made grids (`data_tests.cpp`).

Verified on the real ROM (`native/tests/rom_tests.cpp`, on Pokémon Emerald (US) built from
the decomp with `make rom`, from states reached by playing a new game; expected values come
from the decomp's map data and scripts):

- The snapshot and grid in Littleroot, its houses, the lab, Route 101 and Oldale: positions
  (against `gSaveBlock1Ptr`), map sizes, warp destinations, collision and behaviours, the
  objects the game has loaded, running shoes, and the start menu's items as the story adds
  them.
- Map features: Littleroot's houses (May's mirrored), lab and signs, Oldale's Pokémon
  Center and Mart (each with its door in its bottom row), and Route 101's ledges, seen from
  the route and in Littleroot's margin.
- Walking, running (8 frames a tile outdoors with B, 16 indoors, each step's `step_frames`), ledge jumps (coordinates
  and the jumping flag frame by frame, one way only), crossing the connection north to
  Route 101 (`map_shift`, the `map_changed` event, no snapshot with the player off its map),
  door and mat warps (`TRANSITION` throughout, the map-load callbacks, the grid switching
  the first frame the map is loaded), stairs, and the fade over a warp (so
  `gPaletteFade`'s bitfields, assumption 1 below, hold).
- Intents: interact (signs, an NPC), not_adjacent and no_such_object, face, advance text; the
  text printing a character at a time and closing.
- The start menu (assumptions 5, 7, 8 and 9 below): opening without a `SCREEN` frame, the
  cursor wrapping and remembered, EXIT, coming back from the bag; and the save dialog's
  location, rows and player name, both saving and not.
- A wild battle: `SCREEN` with a battle once it starts, the slice transition's intro flashes
  and main effect (`field_composite` sliding the field off line by line), and back to the
  overworld.

**Not yet verified on a real ROM:**

1. ~~`gPaletteFade` bitfields~~ (verified by the warp fade).
2. Mode heuristics in scripted cutscenes, e.g. whether any field effect leaves controls
   locked with no script running for a long time. (The tests' route plays through the
   intro's cutscenes by watching the mode, which is weak evidence that they hold.)
3. That walking across a connection really leaves a frame unfinished.
   The real-ROM test only checks that no snapshot is half loaded, not that a frame was held.
4. Maps with weather that tints the palettes (rain, fog, …) fade in through the weather
   code rather than `gPaletteFade`, so `fade` reads 0 there while the GBA screen is
   still dark.
5. ~~The start menu's callback and cursor~~ (verified).
6. The dialogue frame check in window frame types other than the default.
7. ~~Returning from the bag~~ (verified; the party screen isn't tested).
8. ~~Opening the start menu~~ (verified).
9. ~~Choosing an item~~ (verified for EXIT and SAVE).
10. Battle transitions other than the wild slice: White Bars, Clockwise Wipe, Grid Squares,
    Blur, Wave, Ripple, the trainer ones (Pokéball trail, Angled Wipes, Shuffle, Big
    Pokéball, Swirl), mugshots (Elite Four, Champion), Aqua/Magma, the legendaries and the
    Frontier. That mGBA's `io` block holds the DMA and video registers as written.
11. The save dialog's Pokédex count and play time against the GBA's.

Run `make rom && make test` for the bridge, and compare the Godot client's status panel with
the GBA screen beside it.

## Not done yet

- Battle intents and the screens behind the start menu (bag, party…). These currently use
  the SCREEN fallback.
- The one other multichoice that builds its own list, the Lilycove S.S. Tidal's
  (`CreateLilycoveSSTidalMultichoice`), reads its table entry, which may list options the
  game left out.
- Sprite-level interpolation data for NPCs (the client gets tiles plus a `moving` flag).
- Real art for more of the 3D layer: what `client/src/world_view_3d.cpp` has no model for is a plain shape.
