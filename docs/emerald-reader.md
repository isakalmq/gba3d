# Reading Emerald

How `emerald::EmeraldReader` (`native/src/emerald_reader.cpp`, and `field_sprites.cpp` for what the
field draws as sprites) turns Pokémon Emerald's memory
into the snapshot that [emerald-bridge.md](emerald-bridge.md) describes: which symbols,
tasks and structs each field comes from, with the decomp's names. A second game gets a reader
of its own; the contract stays the same.

The reader reads the game's task table once a frame (`Tasks`) and then each concern in
turn (the field and its people, texts, menus, the start menu and save dialog), before it
decides the mode ([Modes](emerald-bridge.md#modes)).

## Objects

`fade` is the game's screen fade (how far `gPaletteFade` has blended the screen toward its
colour, fully faded while a map loads, and a battle intro's grey flash), for views to
mirror over their own picture.
Objects the game hides (the player in a doorway) have `invisible` set.
An object partway through a step has `step_frames`, how many frames that step takes: the
length of the movement action it is running (`gObjectEvents[i].movementActionId`), from the
game's per-action step speeds (`step_frames` in `bpee.json`; 16 walking, 8 running, 4 on the
Mach Bike at full speed, 2 sliding on ice, 32 for a ledge jump). It is 0 standing.

## Berry trees

A berry tree is an object with one of the graphics `BERRY_TREE`, `BERRY_TREE_EARLY_STAGES` and
`BERRY_TREE_LATE_STAGES` and the movement type `MOVEMENT_TYPE_BERRY_TREE_GROWTH`, which tell neither what grows
there nor how far it has grown. The reader takes both from the object's sprite, as `ObjectInfo::plant`: the
picture table it draws from (`images`, one of `gBerryTreePicTablePointers`) is its kind, and its animation
(`animNum`) its stage, `planted`, `sprouted`, `taller`, `flowering` or `berries`. The save has them too
(`berryTrees`), but the sprite changes in step with the screen: a tree that grows in view sparkles first.

The kinds are the pictures' names. Some berries share one (NANAB grows on an Iapapa tree), so there are 30 kinds
for 43 berries. Bare soil is a hidden object (`invisible`). The table of pictures, the stages and the movement
type are `plants` in `bpee.json`.

## Ledge jumps

A ledge jump takes 32 frames, but the game doesn't move the jumper's coordinates two tiles at
once: they move onto the ledge tile when the jump starts and on to the landing tile halfway
through (`InitJump`, `UpdateJumpAnim`). By the coordinates alone it looks like two steps, so
an object also reports `jumping` while its movement action (`movementActionId`) is a two-tile
jump (`MOVEMENT_ACTION_JUMP_2_*`, read from `bpee.json`'s `movement_actions`).

## Footprints, tire tracks and ripples

The game leaves marks behind anyone who moves (`GetAllGroundEffectFlags_OnBeginStep` and
`_OnFinishStep` in `event_object_movement.c`): footprints on the sand tile they leave
(`MB_SAND`; deeper ones on `MB_DEEP_SAND`), tire tracks there instead on a bike (the sprite's
`tracks` is `TRACKS_BIKE_TIRE`), and a ripple where they finish a step on `MB_POND_WATER`,
`MB_PUDDLE` or `MB_SOOTOPOLIS_DEEP_WATER` (`MetatileBehavior_HasRipples`), surfing included.
Each is a sprite, so the reader (`read_marks`) looks through `gSprites` for the ones made from
their templates (`gFieldEffectObjectTemplate_SandFootprints` and the rest: `bpee.json`'s
`ground_marks`). A field sprite's position follows the camera (`SetSpritePosToMapCoords`): its
`x` is the map position's pixel less the camera's map position (`gSaveBlock1Ptr->pos`),
`gTotalCameraPixelOffsetX` and how far `gFieldCamera` is into a step (a tile more while it
moves), so turning that round gives its map position whatever the camera did since.

Which animation a track plays says which way it goes: the walker's direction for footprints,
and for tire tracks the two edges of the tile the track joins (`bikeTireTracks_Transitions`:
straight on, or a turn such as `NWCornerTurn`). Tracks count their frames in `data[1]`; they
flicker from frame 41 and are removed after 56 (`FadeFootprintsTireTracks_Step0/1`). A
ripple plays its animation once (`sAnim_Ripple`, 79 frames), so its age is how far that got.
The generator reads all of these from the decomp. The ripple lies at the mover's feet, 6
pixels below the middle of their tile (`DoRippleFieldEffect`). The real-ROM tests walk and
ride the Mach Bike over Route 104's beach and surf Petalburg's pond.

## Bursts of water, dust and leaves

The game draws these as sprites too (`src/field_effect_helpers.c`): ash coming off the grass or flying up round a hidden
trainer, steam, splashes in puddles and round the feet of someone wading, dust or leaves where a jump lands, the grass
opening under a step, deep sand, bubbles over seaweed, and the sparkles of berry trees and hidden things. `read_effects`
finds them by their template and the animation they play, as some share a template: a splash in a puddle plays once,
and one round someone wading goes on. `EFFECTS` in `tools/gen_emerald_data.py` lists them, and the generator reads from
the decomp how far below the middle of its tile each is drawn (`bpee.json`'s `effects`).

Left out, as they aren't something that flies off: long and short grass bending, the water of the hot spring, and
Secret Power's pictures. The leaves of a tree being cut are left out as well, because their sprites aren't placed on the
map but on the screen. The real-ROM tests (`rom_effects_tests.cpp`) walk through tall grass, ash, shallow water and
puddles and jump off two ledges. The rest are only known from the decomp.

## Clouds in the water

`WEATHER_SUNNY_CLOUDS` (Route 120 from y 61 on, and Faraway Island's entrance) mirrors three clouds in the
ponds and puddles (`src/field_weather_effect.c`): sprites made from `sCloudSpriteTemplate`, behind the
ground's tiles, so they show only where those are see-through. `read_clouds` finds them by that
template and places them on the map like the marks above. `UpdateCloudSprite` moves them a pixel
west every other frame, for ever: the hardware keeps 9 bits of a sprite's x and 8 of its y, so
each comes round again every 512 by 256 pixels, 32 by 16 tiles. The weather fades them in and out through
the blend register (`Weather_SetTargetBlendCoeffs`), which gives their opacity: 12 of 16 at most.
The template and the step are generated from the decomp (`bpee.json`'s `clouds`). A real-ROM
test flies to Lilycove and walks to Route 120.

## Weather

`read_weather` reads `gWeather` (`struct Weather`, `include/field_weather.h`): `currWeather`, and
`colorMapIndex`, the step of colour the palettes are on. Steps 1 to 3 darken (rain, shade), 19 is a lightning
bolt, and -1 to -6 a drought, so that one number carries every fade and flash. While the screen fades in
(`palProcessingState`) the picture already has the weather's colours but the step is only set at the end,
so the weather's own step counts then. `curRainSpriteIndex` is how many drops fall: 10 in rain, 16 in a
thunderstorm, 24 in a downpour. Ash, sand, fog and the haze under water fade in
through the sprites' blend, `currBlendEVA`, each up to its own strength (`haze_blends`): 16, 16, 12 and 4.
The numbers are generated from the decomp (`bpee.json`'s `weather`). A
map's weather comes from its header, its scripts (`setweather`) and its weather coord events, and
Route 119's and 123's change by the day (`sWeatherCycleRoute119`). Real-ROM tests walk into Route 120's rain and
Route 113's ash.

## The Pokémon the player surfs on

`Snapshot::surf_mount` is the "surf blob" of `src/field_effect_helpers.c`, the one sprite made from
`gFieldEffectObjectTemplate_SurfBlob`, placed on the map like the marks above. `FldEff_SurfBlob` makes it as
the player starts to jump onto it (`SurfFieldEffect_JumpOnSurfBlob`), and `Task_WaitStopSurfing`
removes it once they have landed ashore, so it says more than `PLAYER_AVATAR_FLAG_SURFING`, which is set before
the jump and cleared before the player has left. Its bob state (the low 4 bits of `data[0]`) says whether
the player sits on it (`ridden`: `BOB_PLAYER_AND_MON`) or it is alone. It bobs by its `y2`
(`UpdateBobbingEffect`): a pixel every 4 frames, or every 8 beside land, turning round every 16. The reader fills in
the way between two pixels (`rise`, `rise_speed`). The template, the `data[]` it uses and the frame
masks are generated from the decomp (`bpee.json`'s `surf_mount`).

The jump is `MOVEMENT_ACTION_JUMP_SPECIAL_*`: 32 frames and as high as a ledge jump, but one tile, with
the coordinates moved once, as it starts. The player reports `mounting` during it. A real-ROM
test jumps onto it in Petalburg's pond, swims out and back, and jumps off.

## Icons over people's heads

The "!" over a trainer who sees the player, the "?" and the heart are sprites (`trainer_see.c`,
`SetIconSpriteData`), found by their templates. Their `data[]` say whose head it is, as a local id and a map, and
the field effect that made them, which tells the icons apart. `bpee.json`'s `emotes` holds the templates, those
places and the effects; the person's `ObjectInfo::emote` is set for as long as the sprite is there. The sprite rises
5 pixels in its first frame and one less in each that follows until it is back (`gen3::EmoteSpeed`).

## Trainers in the ash

A trainer with `MOVEMENT_TYPE_BURIED` (Route 113) is `buried` while their object event's `fixedPriority` flag is
set: the game draws them behind the ground's top layer then. They jump out when they see the player or are
spoken to (`JumpInPlaceBuriedTrainer`), which clears the flag as the jump starts, and are `unearthed` from
then on: they keep the trainer type `TRAINER_TYPE_BURIED`. They see one tile, so they never walk away from
their heap, and the game leaves its metatile under them. Both types are `buried` in `bpee.json`.

## Doors

The game draws a door opening and closing itself (`src/field_door.c`), in the tiles of the
map: the map buffer doesn't change. `Task_AnimateDoor` steps through three pictures and the
closed door, 5 frames each, for doors in `sDoorAnimGraphicsTable` whose tile behaves as
`MB_ANIMATED_DOOR` or `MB_PETALBURG_GYM_DOOR`. The reader (`read_doors`) turns the task's place
in its list of pictures into how far open the door is, evenly over those 20 frames, and tells
opening from closing by which list it is. Between the two nothing in memory says the door is
open, so it carries over from the previous snapshot (a state loaded in that moment shows it
closed, except on the way out of a door, where `Task_ExitDoor` has its tile). The real-ROM
tests go in and out of Brendan's house, and watch Mom come out of it in the opening scene. The
Battle Tower's double door is reported by its left tile alone.

## Battle transitions

A battle starts on the field: `BattleTransition_StartOnField` switches `callback2` to
`CB2_OverworldBasic` and starts `Task_BattleTransition`. Its intro (task steps 0-1,
`Task_BattleTransition_Intro`) flashes the field grey three times. Through the intro the
snapshot still describes the field (`TRANSITION`, `map_loaded` true), with the flash as
`fade`, so the client keeps its own view. From step 2 the main effect (a wipe, swirl,
mugshot…) blacks the screen out, and the field still counts as shown until the battle
takes over: `field_composite` says how the game's screen shows the field, pixel by pixel
(next section). Without a reference to compare with (a state loaded mid-transition) the mode
is `SCREEN`.

## The game's screen over the field (`field_composite`)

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
`items`, the options' labels where the bridge knows them. Yes/no labels come from the data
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
(mode `TRANSITION`, `MenuKind::Start`), so a client can draw it under the fade and it
doesn't blink out and back in once the fade ends.

## The game data

`native/data/bpee.json` is generated by `tools/gen_emerald_data.py` from the pret
decomp and the `pokeemerald.sym` that pret publishes on its `symbols` branch. It holds
addresses, enum values, map and object names, the text encoding, and the offsets of the
struct fields the reader reads (constants such as `OBJECT_EVENT_LOCAL_ID`, written in the
generator with the decomp struct they come from; `check_layouts` holds them to the symbols'
sizes). Bit positions inside a field are read in `emerald_reader.cpp`.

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
  `gPaletteFade`'s bitfields, item 1 below, hold).
- Intents: interact (signs, an NPC), not_adjacent and no_such_object, face, advance text; the
  text printing a character at a time and closing.
- The start menu (items 5, 7, 8 and 9 below): opening without a `SCREEN` frame, the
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
