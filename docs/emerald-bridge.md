# The bridge: snapshots up, intents down

The bridge (`native/`, C++20, a static library the Godot client links) runs Pokémon Emerald
(US) and works from the game's *meaning* rather than its pixels: where the player and NPCs
are, which map you're on, whether a dialogue or a battle is running. The client draws its own
world, in 2D or 3D, and drives the real game underneath it.

This page is the contract between the bridge and a client. How the Emerald reader gets each
field out of the game's memory is in [emerald-reader.md](emerald-reader.md).

## The contract

The GBA is the only source of truth. The client never stores game state, only
presentation state (camera, interpolation, its own UI). If they disagree, the client
snaps to the GBA.

| Direction | What | Shape |
|---|---|---|
| client → GBA | **Raw input**: the player moving and pressing buttons, as on a GBA | `raw_keys` (held every frame) |
| client → GBA | **Intents**: actions the client wants carried out | `Intent::face(dir)`, `interact(local_id)` / `interact_at(x, y)`, `advance_text()`, `choose(i)`, `press(buttons)` |
| GBA → client | **Snapshot**: what is true now | map, player, 16 NPCs, mode, text, menu, battle cursors, whether the map is loaded, the screen fade, plus each intent's status |

Events (`EventKind`: `map_changed`, `text_opened`, `battle_started`, … as `event_name` writes them) aren't sent. They're
derived by comparing consecutive snapshots (`native/src/events.cpp`), so none can be lost
or arrive out of order.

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
- **Battles** start on the field, and the snapshot describes the field (`TRANSITION`) through
  the transition's intro; from its main effect on, `field_composite` says pixel by pixel where
  the game's screen still shows the field, until the battle takes over (`SCREEN`). How that
  is read: [emerald-reader.md](emerald-reader.md#battle-transitions).

## The loop

`Host::step()` (`native/src/host.cpp`) runs exactly one GBA frame, synchronously,
inside the client's process:

```
keys = controller.step(last_snapshot) | raw_keys         # intent -> buttons, plus direct input
core.set_keys(keys); core.run_frame()                     # libmgba, in-process
snapshot = EmeraldReader(core).read()                     # via pokeemerald symbols
events = diff(previous, snapshot)
```

`EmeraldReader` (`native/src/emerald_reader.cpp`) is the game-specific part: where each
snapshot field comes from in Emerald's memory is in [emerald-reader.md](emerald-reader.md).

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

Every snapshot has exactly one mode (`Mode`: `Mode::Overworld` and so on, written in
capitals in these docs). It decides which intents are accepted, and a mode change ends any
intent that can't continue:

| Mode | When (in Emerald) | Accepted |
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

## What the snapshot carries

Besides the map, the player and the objects (each with its facing, `step_frames` while it
steps, `jumping` over a ledge, `mounting` as the player jumps onto the Pokémon they surf on or off it, `buried` while a trainer hides in the ash and `unearthed` once they are out, `invisible` when the game hides it, `emote`: the icon over their head, such as a trainer's "!", and its `level`: the
elevation it came from, which tells who is on a bridge from who is under it, and for a berry tree its `plant`: what
grows there and how far it has grown), the mode and the screen
`fade`, the snapshot has a field for each thing on screen that a view draws itself:

- `text`: the message box (or a PokéNav call), `full` and `shown` so far, `waiting` at a
  prompt, and `box()`, the lines the box holds now;
- `menu`: the open menu, its `MenuKind`, items, cursor and window;
- `save_info`: the info window beside the save dialog;
- `map_popup`: the location name sliding in on entering a map;
- `fly`: Fly's animation, the bird and whether the player rides it;
- `surf_mount`: the Pokémon the player surfs on: its tile, which way it faces, whether the player sits on it, and how
  high it bobs;
- `field_move_banner`: the part of the screen a field move's banner covers;
- `field_composite`: during a battle transition, which pixels of the game's screen still show
  the field, and how far the field has faded (`field_fade`);
- `window_frame`: the window frame chosen in the options;
- `marks`: footprints and tire tracks on sand and ripples on calm water, which anyone moving
  leaves (the player, on foot, on a bike or surfing, and NPCs): each with where it lies, which
  way it goes, and how old it is against how long it lasts;
- `effects`: the bursts of water, dust, ash and leaves the game is drawing, where someone steps, lands or works: each
  with its kind, where it is, and which step of its animation it is at;
- `clouds`: the clouds mirrored in still water in some weather: where each is on the map, how
  far apart its copies lie (`repeat_x`, `repeat_y`), how fast they drift and how strongly they show;
- `weather`: its kind, how many drops fall (of the heaviest rain's), how far ash, sand, fog or the haze under water has come in (`haze`), and how far the game has coloured the
  field for it, each from 0 to 1: rain's `dark`, a lightning bolt's `flash`, a drought's `glare`;
- `doors`: every door that isn't closed, with its tile, how far open it is (0 to 1) and how
  fast that changes: the player's as they go in or come out, or one a script opens.

[emerald-reader.md](emerald-reader.md) says how each is read in Emerald and what has been
checked on the real game.

## Intents and how they end

An intent is an `Intent` (`native/src/controller.hpp`): an id the caller picks and its
arguments, one of the `intent::*` structs (`Intent::args`, a variant; `kind()` says which).
Each ends `done` or `aborted` with a reason:

- `interact(local_id)` / `interact_at(x, y)`: for a target next to the player. Turns to
  it and presses A; `done: started:script` once the game reacts. It never walks:
  `aborted: not_adjacent` if the target isn't on a neighbouring tile.
- `face(dir)` turns in place without stepping.
- `advance_text(until_closed = false)` presses A once. With `until_closed` it keeps
  going, but stops when a menu appears so it never answers one by accident.
- `choose(i)` moves the yes/no, multichoice or start menu cursor and confirms;
  `choose(-1)` presses B (which also closes the start menu).
- `press(buttons, frames)` holds buttons for a number of frames.

Other reasons: `script`, `screen:BattleMainCB2`, `transition` (the game took control),
`replaced` (a newer intent), `user_input` (raw input), `nothing_happened`.

## Map grid

`native/src/map_grid.cpp` reads `gBackupMapLayout`, the current map plus a 7-tile margin that
holds the connected maps. On each loaded frame, `GridReader::read_if_changed` samples the
buffer once into reusable storage. It compares the bytes and layout with the last successful
decode and decodes that sample only on a change. For each tile it gives the collision bits,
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

## Not done yet

- Battle intents and the screens behind the start menu (bag, party…). These currently use
  the SCREEN fallback.
- The one other multichoice that builds its own list, the Lilycove S.S. Tidal's
  (`CreateLilycoveSSTidalMultichoice`), reads its table entry, which may list options the
  game left out.
- Sprite-level interpolation data for NPCs (the client gets tiles plus a `moving` flag).
- Real art for more of the 3D layer: what `client/src/world_view_3d.cpp` has no model for is a plain shape.
