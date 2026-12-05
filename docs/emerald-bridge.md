# Emerald bridge: snapshots up, intents down

The bridge (`bridge/`, C#) is specific to Pokémon Emerald (US) and works from the
game's *meaning* rather than its pixels: where the player and NPCs are, which map you're on,
whether a dialogue or a battle is running. The goal is a client, eventually 3D, that
draws its own world and drives the real game underneath it.

## The contract

The GBA is the only source of truth. The client never stores game state, only
presentation state (camera, interpolation, its own UI). If they disagree, the client
snaps to the GBA.

| Direction | What | Shape |
|---|---|---|
| client → GBA | **Raw input**: the player moving and pressing buttons, as on a GBA | `RawKeys` (held every frame) |
| client → GBA | **Intents**: actions the client wants carried out | `Face(dir)`, `Interact(localId)` / `InteractAt(x, y)`, `AdvanceText()`, `Choose(i)`, `Press(buttons)` |
| GBA → client | **Snapshot**: what is true now | map, player, 16 NPCs, mode, text, menu, battle cursors, whether the map is loaded, the screen fade, plus each intent's status |

Events (`map_changed`, `text_opened`, `battle_started`, …) aren't sent. They're
derived by comparing consecutive snapshots (`bridge/Events.cs`), so none can be lost
or arrive out of order.

## Changing maps

The map changes in two ways, and the snapshot says which:

- **Walking across a connection** (Littleroot to Route 101): the game loads the next map
  in the middle of a step and renumbers every coordinate. The snapshot of that frame has
  `MapShift` (from `gCamera`): add it to a position on the old map to get the same place on
  the new one, so a view can carry a step on instead of jumping. `map_changed` says
  `via=connection` with `dx`/`dy`.
- **Warps** (doors, stairs, mats, flying): the screen fades out, the snapshot's map id
  changes, then the map loads over several frames (`TRANSITION`) and fades back in.
  `MapLoaded` is false from the map id change until the new map runs, so in between the
  objects and the grid are not the new map's yet; once it's true they are, even while the
  game is still fading in with controls locked. `map_changed` says `via=warp`.

`Fade` is the game's screen fade (how far `gPaletteFade` has blended the screen toward its
colour, and fully faded while a map loads), for views to mirror over their own picture.
Objects the game hides (the player in a doorway) have `Invisible` set.

## The loop

`EmeraldHost.Step()` (`bridge/EmeraldHost.cs`) runs exactly one GBA frame, synchronously,
inside the client's process:

```
keys = controller.step(last_snapshot) | raw_keys         # intent -> buttons, plus direct input
core.set_keys(keys); core.run_frame()                     # libmgba, in-process
snapshot = read_snapshot(core)                            # via pokeemerald symbols
events = diff(previous, snapshot)
```

The emulator is libmgba behind a small C API (`host/gbahost.c`, loaded with P/Invoke by
`bridge/Core.cs`). Memory is read straight from mGBA's own buffers. The
loop has no sockets, threads or dropped frames, and both sides always agree on which
frame it is. To hold the game, e.g. while a 3D door animation finishes, the client
simply doesn't call `Step()`.

A frame ends when the GBA reaches VBlank, not when the game finishes its work. Usually
the game is long done and waiting, but some work runs over: loading the next map when the
player walks across a connection leaves memory half updated at the end of the frame (the
new map named, the objects not moved yet, the map buffer half copied). So the host only
reads frames the game finished: Emerald's `WaitForVBlank` clears the VBlank bit of
`gMain.intrCheck` and spins until the VBlank interrupt sets it, and the frame ends before
that interrupt is handled, so a set bit means the game was still busy. On such a frame the
last snapshot stands (with the new frame number). After 30 unfinished frames in a row the
host reads anyway, so a game that never looks finished can't freeze the client.
`CoreTests` checks the mGBA timing this relies on with a tiny hand-assembled ROM.

## Modes

Every snapshot has exactly one mode. It decides which intents are accepted, and a
mode change ends any intent that can't continue:

| Mode | When (from memory) | Accepted |
|---|---|---|
| `OVERWORLD` | `gMain.callback2 == CB2_Overworld`, field controls unlocked, on foot or surfing | `face`, `interact` |
| `SCRIPT` | field controls locked and a script, message box or yes/no/multichoice menu is active | `advance_text`, `choose` |
| `DIRECT` | on the Mach or Acro bike | raw input only (client mirrors) |
| `MENU` | the start menu's list is open over the overworld (`Task_ShowStartMenu` running `HandleStartMenuInput`, or on its first step, which sets it); while `StartMenuTask` builds the menu it's `TRANSITION` | `choose` |
| `SCREEN` | battle, bag, title, intro… (any other `callback2`), and the start menu's save dialog | raw input only; show the GBA screen |
| `TRANSITION` | palette fade, map load (`CB2_LoadMap` → `CB2_DoChangeMap` → `CB2_LoadMap2`, `CB2_ChangeMapMain` for cave warps, and the `CB2_ReturnToField*` callbacks that rebuild the field after the bag, party and other screens), locked with nothing running | nothing; wait |

`Press()` and raw input work in every mode. The player is moved with raw input (the
d-pad, B to run), never by the bridge. Raw input in `OVERWORLD` cancels the running
intent (`aborted: user_input`).

## Dialogue text

`Snapshot.Text` is the field message box (window 0's text printer reading `gStringVar4`):
`Full` is the whole message, `Shown` what has been printed so far, so it grows a character
at a time as the game prints. Page prompts (`\p`) decode as a blank line and scroll prompts
(`\l`) as a newline. `Waiting` is set while the printer stops for A/B at a prompt
(`RENDER_STATE_WAIT`, `_CLEAR` or `_SCROLL_START`), when the game shows its down arrow.
`Text.Box()` is what the message box holds at that moment: the last two lines of the
current page, which is what a client draws in place of the GBA's box.

The text stays in the snapshot for as long as the box is on the GBA screen, not just while
it prints. Emerald sets `sFieldMessageBoxMode` back to hidden the moment printing ends
(`waitmessage` waits for that), but the box and its frame stay up until the script runs
`release`, `releaseall` or `closemessage`. So the bridge also counts the box as open while
its frame is drawn: the frame's top-left tile (`DLG_FRAME_CORNER_X/Y`) in BG0's tilemap
buffer (`sGpuBgConfigs2[0].tilemap`) is one of the dialogue frame's tiles
(`DLG_FRAME_TILE_FIRST`..`_END`). Without this the client's box vanished while the game's
box still waited for A.

`Snapshot.WindowFrame` is the window frame the player chose in the options (0-based; in
Emerald `optionsWindowFrameType`, "Type 1" to "Type 20", from `gSaveBlock2Ptr`). The client
styles its windows with it.

## Menus

`Snapshot.Menu` is the open menu: its `Kind` (`yesno`, `multichoice`, `start`), the cursor
and its range, and `Items`, the options' labels where the bridge knows them. Yes/no labels
come from the data (`gText_YesNo`). The start menu's items are the action ids the game built
(`sCurrentStartMenuActions`, `sNumStartMenuActions` of them), labelled from the data
(`start_menu_actions`, from `sStartMenuItems` and `src/strings.c`), with `{PLAYER}` replaced by
the player's name from the save; its cursor is `sStartMenuCursorPos`, which the game keeps
between openings. Choosing an item puts its callback in `gMenuCallback` (the callbacks are in
the data too, `start_menu_callbacks`), and the menu stays on the GBA screen until that runs:
a frame later for EXIT, after the fade-out for items with a screen of their own. The snapshot
keeps the menu through that (`TRANSITION`), so it doesn't vanish early. Then the save dialog
falls back to `SCREEN` for now, and the other screens are full screens of their own.

Coming back from such a screen, the game rebuilds the field (`CB2_ReturnToFieldWithOpenMenu`,
`TRANSITION`), redraws the menu, and fades in with it already open
(`Task_WaitForFadeShowStartMenu`). The snapshot carries the start menu through that fade-in
(mode `TRANSITION`, `Menu.Kind` "start"), so a client can draw it under the fade and it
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

`bridge/MapGrid.cs` reads `gBackupMapLayout` every frame the map is loaded: the current
map plus a 7-tile margin that holds the connected maps. For each tile it gives the collision bits,
elevation and metatile behavior (grass, water, ledge, door…), which the views use to
build their world. Runtime changes (opened doors, cut trees, `setmetatile`) are always
current, and `EmeraldHost.GridVersion` changes whenever the grid does. It also carries
the layout's border block (what the game draws outside the map) and the primary and
secondary tilesets; `bridge/MapFeatures.cs` uses the primary to find trees, flower beds,
signs and tall grass for the views to dress.

## Ground heights

The grid's elevation is not a height. It is a collision layer: the game only lets you
walk between tiles of the same elevation, with 0 (stairs, transitions) and 15 (bridges)
going with any (`IsElevationMismatchAt`). Water is 1, ordinary ground 3, and some maps
use 4-9 for terraces or bridge decks. But a whole mountain route can be elevation 3
(Route 112 is): the height is painted into the tiles, as cliff faces.

So `bridge/MapShape.cs` works the heights out from the cliffs the map draws
(`EmeraldHost.Shape`, solved again for each new grid). `bridge/data/shapes_bpee.json`
(`TileShapes`) says which metatiles are cliff faces, rims (a plateau's back edge), plateau
tops and stairs, and on which side the higher ground lies. On the GBA a vertical surface
takes up tile rows, so a face drawn k rows deep stands k levels high. The solver:

1. joins tiles that must be at the same height into regions: walkable neighbours the game
   lets you walk between, all water (the game walls off open sea with blocked water), and
   plateau tops along their edges;
2. relates regions by their cliffs: a south-facing face k rows deep is k levels, stairs k
   rows long climb k levels, a side face or a rim only says "higher" (by 1, unless
   something else says more). Stairs are walked, so where stairs join two regions they
   win over faces between the same two (a face run can carry on into a neighbouring rock).
   Where faces between the same two regions disagree on their depth, each column votes once
   and the most common depth wins, the smaller on a tie: a column can stack one face's end
   over the next one's start and read twice as deep;
3. treats everything else that touches (trees, blocked filler) as probably level with it;
4. spreads levels from the sea (on a map at least 1/20 water, any body of 64+ water tiles
   is level 0; a pond on a mostly-land route is not, since it may lie above ground that
   would then be squashed flat at 0), then from the
   largest region left, cheapest evidence first, so cliffs win where the map disagrees
   with itself (a forest running from a plateau down past the cliff's end);
5. refines that over the whole map at once: each main region (ground, water, plateaus) in
   turn moves to the level that best fits all its evidence, until none moves. A measured
   cliff or stairs wants its exact height and weighs most, a guessed cliff only wants "at
   least 1 higher", a soft join wants "level" and weighs least; a misfit costs its size
   times its weight, so one contradictory drawing can't drag a region away. The spread alone
   let one guess settle a plateau before a longer chain of measured cliffs got there (Route
   111 east of the Winstrates' house). Trees and filler are then spread again.

Face tiles take their top's level (in 3D the face rows are the plateau's front edge; they
are blocked, so walkable tiles stay where the game has them), and stairs have a bottom and
a top level. A face whose top is hidden (it runs up behind a building or a tree, and down
into another rock) takes the highest face beside it, so it stands with the rest of its wall
rather than leaving a notch in it. `MapShape.ConflictTiles` lists faces whose height the
result contradicts, counted against every cliff the map draws, including those the steps
above set aside (so setting a reading aside never hides a conflict). How each map comes out is in `tools/mapcheck/results_bpee.txt` (below):
Routes 101-104 come out right; mountain maps (Route 111, Mt. Pyre) and maps whose secondary
tileset has no labels yet have conflicts, and are partly flat. Ledges
stay flat for now, and bridges are level with what they cross.

Walkability is never taken from the shapes: collision always comes from the game.

The labels come from `tools/gen_tile_shapes.py`: a classifier reads each metatile's pixels
in the General tileset's rock palette (top, face, and the grey outline where a face meets
lower ground), and `tools/tile_shapes/bpee.json` holds the hand-checked corrections and the
labels for secondary tilesets (which reuse the rock palette for pipes and signs, so they are
not classified automatically). The General tileset is checked in full; of the secondary
tilesets, Rustboro's, Mauville's and Mossdeep's cliffs are. To label another, render its
tiles (`--sheet`), add its tiles to the label file and regenerate:

```bash
python3 tools/gen_tile_shapes.py pokeemerald --sheet gTileset_Fortree /tmp/fortree.png
python3 tools/gen_tile_shapes.py pokeemerald
```

Another game brings its own label file and table; the solver needs nothing else.

### Checking every map

`MapShapeCheck` checks a solved map against what the game itself says, things that must
hold whatever the solver does:

| rule | fails where |
|---|---|
| `cliff` | a south-facing cliff the solved heights contradict (`ConflictTiles`) |
| `step` | two tiles the game lets you walk between are at different heights |
| `stairs` | stairs don't climb, or don't meet the ground at their bottom or top |
| `face` | a cliff face is no higher than the walkable ground in front of it (a notch or pit in a wall) |
| `ledge` | a ledge jump lands higher, or more than a level lower, than it starts |

`tools/mapcheck` runs it on every outdoor map of a pokeemerald checkout (read from the
decomp's layouts, no ROM needed) and writes one line per map to
`tools/mapcheck/results_bpee.txt`, which is committed: after changing the solver or the
labels, its diff says which maps got better or worse. `tools/map_report.py` then draws each
failure on the GBA's own tiles, a screen's worth around it with the solved levels, on one
page:

```bash
make mapcheck DECOMP=pokeemerald      # results_bpee.txt, and build/mapcheck/index.html
dotnet run --project tools/mapcheck -- pokeemerald --map Route111_Layout 110 130   # one map's levels and failures
```

## Data

`bridge/data/bpee.json` is generated by `tools/gen_emerald_data.py` from the pret
decomp and the `pokeemerald.sym` that pret publishes on its `symbols` branch. It holds
only addresses (including every tileset's, for the shape table), enum values, map and
object names, and the text encoding. Struct
offsets used by the reader are written next to each read, with the decomp struct they
come from.

## What has been verified, and what hasn't

Verified here:

- The in-process core (libmgba via `host/libgbahost.so`) was checked on a homebrew test
  ROM during development: stepping, memory reads and savestates, and a renderer-based
  check matched mGBA's framebuffer exactly on 122/122 frames.
- Raw-input movement (walking, running, triggers, encounters, map connections, door and
  mat warps) and the
  intents (turning, talking, dialogue, yes/no) work against `bridge/FakeEmerald.cs`. The fake uses the real symbol addresses and struct
  layouts, and models the game's input rules (turn in place only from a standstill, A
  ignored mid-turn, one new press per release) and its warp sequence (fades, the
  map-load callbacks, walking out of the door), following the decomp.
- The mGBA timing the unfinished-frame check relies on (`CoreTests`, on a hand-assembled ROM).

**Not yet verified:** nothing has been run against a real Emerald ROM, because I don't
have one. Every struct offset comes from the decomp, but these assumptions need
checking first:

1. `gPaletteFade.active` is bit 7 of byte 7, and `y` is bits 6-10 of the halfword at
   +4 (both follow from GCC bitfield packing).
2. Mode heuristics around warps, the start menu and scripted cutscenes, e.g. whether
   any field effect leaves controls locked with no script running for a long time.
3. That walking across a connection really leaves a frame unfinished, as the fake does.
   If it doesn't, nothing is held and nothing changes.
4. Maps with weather that tints the palettes (rain, fog, …) fade in through the weather
   code rather than `gPaletteFade`, so `Fade` reads 0 there while the GBA screen is
   still dark.
5. The start menu: that `gMenuCallback` holds `HandleStartMenuInput` (with the Thumb bit)
   while the list is open, and that `sStartMenuCursorPos` follows the cursor. Before this,
   the bridge looked for `StartMenuTask`, which only runs while the menu is being built, so
   the open menu most likely read as `TRANSITION` on a real ROM.
6. The dialogue frame check: that `sGpuBgConfigs2[0].tilemap` points at BG0's buffer and
   that tile (0,14) holds the frame's corner (tile 0x201) while the box is up, in every
   window frame type, and is cleared when the box closes.
7. Returning from the bag or party: that the `CB2_ReturnToField*` callbacks and
   `Task_WaitForFadeShowStartMenu` run as described above, with no frame of `SCREEN` or
   `OVERWORLD` in between.
8. Opening the start menu: `StartMenuTask` while it's built, then `Task_ShowStartMenu`, whose
   `data[0]` (at +8 in `struct Task`) is 0 on the frame it sets `gMenuCallback`. On that
   frame `gMenuCallback` still holds the last menu's callback, which used to read as the
   save dialog (`SCREEN`) and flashed the GBA screen for a frame.
9. Choosing an item: that `gMenuCallback` holds the item's callback from `sStartMenuItems`
   (with the Thumb bit) until it runs, e.g. one frame of `StartMenuExitCallback` for EXIT.

Run `bridge.tests` with `EMERALD_ROM` (and `EMERALD_STATE`) set (`RomTests.cs`), and
compare the Godot client's status panel with the GBA screen beside it.

## Not done yet

- Battle intents and the screens behind the start menu (bag, party, save dialog…). These
  currently use the SCREEN fallback.
- Multichoice option labels (only the cursor and count are read).
- Sprite-level interpolation data for NPCs (the client gets tiles plus a `moving` flag).
- Audio in the host.
- Real art for the 3D layer (`godot/src/World3D.cs` uses placeholder shapes).
