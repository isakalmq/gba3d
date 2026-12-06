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

## Ledge jumps

A ledge jump takes 32 frames, but the game doesn't move the jumper's coordinates two tiles at
once: they move onto the ledge tile when the jump starts and on to the landing tile halfway
through (`InitJump`, `UpdateJumpAnim`). By the coordinates alone it looks like two steps, so
an object also reports `Jumping` while its movement action (`movementActionId`) is a two-tile
jump (`MOVEMENT_ACTION_JUMP_2_*`, read from `bpee.json`'s `movement_actions`). `FakeEmerald`
jumps the same way.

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

- **Battles** start on the field: `BattleTransition_StartOnField` switches `callback2` to
  `CB2_OverworldBasic` and starts `Task_BattleTransition`. Its intro (task steps 0-1,
  `Task_BattleTransition_Intro`) flashes the field grey three times. Through the intro the
  snapshot still describes the field (`TRANSITION`, `MapLoaded` true), with the flash as
  `Fade`, so the client keeps its own view. From step 2 the main effect (a wipe, swirl,
  mugshot…) blacks the screen out, and the field still counts as shown until the battle
  takes over: `FieldComposite` says how the game's screen shows the field, pixel by pixel
  (see below). Without a reference to compare with (a state loaded mid-transition) the mode
  is `SCREEN`.

### The game's screen over the field (`FieldComposite`)

The transitions rework the field's picture with the GBA's video hardware, and all of them
with the same few tricks, so the bridge doesn't model each transition: it models the
hardware (`GbaVideo.cs`, no Emerald knowledge) and the game layer only says which layers are
the field (BG1-3, palettes 0-12: `FIELD_BGS`, `FIELD_BG_PALETTES`) and what its HBlank
interrupt writes. On every overworld frame the reader keeps a `FieldReference`: the field
backgrounds' scroll, the field's background palettes and the sprite tiles on screen. During
a main effect it reads, line by line, the video registers each line was drawn with
(`ScanlineRegisters`): the I/O registers as the frame left them (mGBA's own register array, which the host exposes as `gh_io`, keeps what
was written), with what HBlank DMA (read from the DMA registers) and the HBlank handler
(`gMain.hblankCallback`: the transitions' `HBlankCB_*`, from `gScanlineEffectRegBuffers[1]`
or `sTransitionData`) wrote after the line before. Then, per pixel, it works out the topmost
layer through the windows and priorities (`GbaCompositor`):

- the field: where its picture comes from (the line's scroll against the reference, so lines
  that slide, wave or ripple move it; in mosaic blocks for Blur), and its brightness from
  `BLDCNT`/`BLDY` (White Bars);
- BG0 graphics (decoded from VRAM: the Pokéball, grid squares, mugshot banners, the
  legendary and Frontier patterns) or a sprite the field didn't have (the Pokéball trail, the
  mugshot trainer and player): the game's own pixel there, or its colour blended over the
  field with `BLDALPHA`;
- nothing (outside every window, the backdrop): the game's own pixel, usually black.

`FieldFade` is how far the field's palettes have been faded since the reference, and to what
(a least-squares fit of every colour, for `FadeScreenBlack`, `BlendPalettes` and the like).
Each line gets the registers the HBlank before it wrote, as mGBA draws it.

`Fade` is the game's screen fade (how far `gPaletteFade` has blended the screen toward its
colour, fully faded while a map loads, and a battle intro's grey flash), for views to
mirror over their own picture.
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
| `SCRIPT` | field controls locked and a script, message box or yes/no/multichoice menu is active; the start menu's save dialog | `advance_text`, `choose` |
| `DIRECT` | on the Mach or Acro bike | raw input only (client mirrors) |
| `MENU` | the start menu's list is open over the overworld (`Task_ShowStartMenu` running `HandleStartMenuInput`, or on its first step, which sets it); while `StartMenuTask` builds the menu it's `TRANSITION` | `choose` |
| `SCREEN` | battle, bag, title, intro… (any other `callback2`) | raw input only; show the GBA screen |
| `TRANSITION` | palette fade, a battle transition's intro, map load (`CB2_LoadMap` → `CB2_DoChangeMap` → `CB2_LoadMap2`, `CB2_ChangeMapMain` for cave warps, and the `CB2_ReturnToField*` callbacks that rebuild the field after the bag, party and other screens), locked with nothing running | nothing; wait |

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
keeps the menu through that (`TRANSITION`), so it doesn't vanish early. The other screens
are full screens of their own, except SAVE's dialog.

The save dialog is a message box over the field. `gMenuCallback` goes
`StartMenuSaveCallback` → `SaveStartCallback` → `SaveCallback`, which runs the dialog's
current step from `sSaveDialogCallback`. The first step (`SaveConfirmSaveCallback`) takes the
start menu down and shows the question, so the snapshot keeps the menu (`TRANSITION`) until
then. From there the mode is `SCRIPT` with `Screen` "save": `Text` is the message (in
`gStringVar4`, printer 0), and at the questions (`SaveConfirmInputCallback`,
`SaveOverwriteInputCallback`) `Menu` is a yes/no menu read from `sMenu` (it has no task of
its own). `Snapshot.SaveInfo` is the info window beside it (`ShowSaveInfoWindow`): the region
map section's name (`gMapHeader.regionMapSectionId`, names in the data's `map_sections`),
then label/value rows: the player's name, the badge flags set, the Pokédex's caught count
once the player has one (Hoenn order from the data's `hoenn_dex`, national once it's
enabled), and the play time. NO goes back to the start menu (`MENU`); after saving, the
menu closes.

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
the layout's border block (what the game draws outside the map) and its two tilesets,
from which the tile classes below find the ground and the objects on it (trees, flower
beds, signs, buildings); `bridge/MapFeatures.cs` turns those into the features the views
dress. `bridge/Ledges.cs` finds ledges from the jump behaviors
alone: which way each ledge tile drops, and which piece of the ridge it is (a straight
run, an end, an outer or inner corner).

## Tile classes: what the map shows

The map grid only has metatile ids. What they *look like* (grass, a path, a house's
wall) comes from a tile classifier: hand-written rules say what each 8x8 GBA tile of a
tileset shows, and a generator expands them over the decomp's metatiles into a table the
bridge embeds.

```
tools/tile_classes/bpee.json  (rules, by hand)  ─┐
pokeemerald data/tilesets/*/metatiles.bin       ─┴─ tools/gen_tile_classes.py ─► bridge/data/tiles_bpee.json
                                                                                  │
MapGrid (metatiles, both tileset pointers) ──────── GroundMap.Build ◄── TileClasses ┘
```

A metatile is 16x16 pixels: four 8x8 tiles in a bottom layer and four in a top layer. The
rules are per tile (optionally per palette), so a path's edge or the dirt in front of a
door is classified where the game draws it, at half-tile resolution:

- `shows`: tiles that show a ground. A top-layer tile that shows ground covers the bottom
  layer's (Littleroot's doorstep patch is drawn over grass). Tall grass and flowers are
  things on the ground, for the object layer, so their tiles show grass.
- `stands_on`: tiles of things standing on the ground (trees, buildings, signs, ledges), by
  the ground under them. In the bottom layer they give that ground, or `covered` when it
  is hidden; in the top layer they don't change it. Most of the GBA's roof edges, canopies
  and flowers are drawn over a bottom layer of plain ground, so that ground comes through.
- `metatiles`: whole metatiles set directly, for tile combinations the tile rules get wrong.

`GroundMap` (`bridge/GroundMap.cs`) builds the ground of the whole buffer, and of the
border block beyond it, from the live grid: four `GroundKind`s per tile (grass, path,
dirt, sand, water, rock, boards, stone). Tileset names come from the layout's tileset pointers
(`EmeraldData.TilesetName`, from the `gTileset_*` symbols). Water is decided by the
metatile behavior instead, so it works in any tileset. Each connected covered area (a
house, a sign) takes the ground most of its edge shows: the ground around it, and the
building's own metatiles that show ground (a roof's corner, a wall's end drawn over
grass). So a house on grass with a doorstep of dirt stands on grass, and the Pokémon
Center at the edge of Oldale's path stands on whichever there is more of around it. A map whose tilesets have no classes yet (indoor maps) is `Classified ==
false`, and views draw their plain floor.

Classified so far: the General and Petalburg tilesets, enough for Littleroot, Route 101
and Oldale, and Rustboro's for Route 104 and Rustboro City (no unknown tiles left in
those five). Rustboro City brought its paving and grey road (stone), Devon Corporation, its
grey and tan houses, the gym (General's tiles in palette 5, Petalburg's gym too), the
fountain, railings and lamps. Route 104 brought rock (rock sides, boulders, ponds' rocky
rims), boards (the pier, the bridges over the pond) and stone (stairs, paving). Route 115
uses Fallarbor's tileset, which draws General's rock tiles with its own palette (11, ash
grey) besides 3, so the rock rules list both; its own tiles are classified only as far as
Route 115 needs. Running the generator prints, for every layout
using classified tilesets, how many quadrants are still unknown and which tiles they are,
and `--preview DIR` draws each map, its classes, and its ground once covered areas are
filled as the bridge fills them, to check the rules against:

```bash
python3 tools/gen_tile_classes.py pokeemerald --preview /tmp/ground --maps LittlerootTown,Route101,OldaleTown
```

### Objects

The second layer is what stands on the ground. The GBA builds a tree, a sign or a house out
of many 8x8 tiles over several metatiles, in both layers (a roof's edge drawn over grass, a
tree's canopy tip drawn into the row above), so objects are tile combinations:

- The rules' `objects.tiles` label each tile, in either layer, `kind` or `kind:role`
  (`tree:root`, `littleroot_house:door`). The generated table keeps both layers, so one
  spot can be part of two objects: Oldale's Mart roof corner is drawn over a tree.
- `ObjectMap` (`bridge/ObjectMap.cs`) groups the live map's labelled half-tiles: touching
  half-tiles of one category make one object. A kind can belong to a category (`"is":
  "building"`); tiles several kinds share are labelled with the category only, and an
  object's kind is the one most of its tiles name. That is how the Pokémon Center and the
  Mart, which share their walls and doors, are told apart.
- Kinds that come in touching runs have a `unit`: a forest splits into 2x2 trees, one per
  `anchor` (a tree's root, the left half of its trunk), and a unit never takes another's
  anchor (where the border forest's half tree meets the map's own); flowers, tall grass
  and signs are one per tile. Route 104's woods (`forest`) are a small tree per tile, and
  its fence one post per tile; its boulders are 2x2 (`boulder`) and 3x3 (`big_boulder`)
  from their top-left corner. The big rocks out of the sea are drawn with the same tiles
  as rock sides, so they are set by metatile (`objects.metatiles`). So are the rocks lying
  on Route 116's mountain (`rock`: 0x0E1, and the 2x2 of 0x093, 0x094, 0x09B, 0x09C). The
  Secret Power tree on Route 115 (0x01E, 0x01F over 0x026, 0x027) is a tree, and the
  Secret Power holes in a rock face (0x1B0, and the red and yellow caves' 0x1A0 and 0x1A8)
  are `secret_hole`, one per tile.
- Where an object stands comes from the map's collision, not the rules: its footprint is
  its tiles the player can't walk on, except those it is only drawn on in the top layer
  over another object (the Mart's roof corner is blocked by the tree under it). A house's
  roof row, a tree's canopy tip and flowers are walked through; a building stands on its
  walls. Walk-through objects (flowers, tall grass) stand on all their tiles.

Each `MapObject` has its kind, category, tiles, footprint, roles (its door's half-tiles)
and anchor. `MapFeatures.Find` turns them into the views' features: a building stands on
its footprint, whole only if the footprint is as wide as its kind's `size` (a stray roof
tile isn't a house), and May's house is Brendan's mirrored because its door is left of
the middle. The generator's `--preview` draws each map's objects (tiles outlined,
footprint filled, doors dotted), grouped the same way, and reports tiles that are
neither ground nor any object.

Another game supplies its own rules file and table (`tiles_<game code>.json`); the classes
and kinds' categories are general, and `MapFeatures.FeatureNames` says which kind is which
feature.

## Heights

How high the ground is isn't in the tiles, and only partly in the game: its elevations are
collision layers (water 1, the ground 3, a bridge 15 for "either"), the same at the top
and the foot of most cliffs (all of Route 112's mountain is 3). So every map layout has a
height map, a text file kept by hand: `bridge/data/heights/bpee/<Layout>.txt`
(`Route101.txt` for `Route101_Layout`), embedded in the bridge.

Heights are in tiles, in steps of 0.5: a ledge is 0.5 high, a rock side 1 for each row of
rock the game draws its face with (the seeder's guess; adjust by hand where it looks wrong). Each tile is one token:

```
0  1.5  -0.5     flat, at that height (ground, water, what trees and houses stand on)
^  v  <  >       a transition rising north, south, west, east: a ledge, a rock side,
                 stairs or a slope (the collision says which can be walked)
nw ne sw se      an outer corner of a transition: only the diagonal side is high
NW NE SW SE      an inner corner: both sides next to the diagonal are high
```

A transition's heights come from the flat tiles at its low and high ends (where a run goes
off the map's edge, that end is one level from the other: a rock face on the map's top row
rises 1 beyond it), and a run of
transitions shares one rise (a rock side three rows tall rising 1 climbs a third a row); a
corner takes the run beside it. Where a run ends on another transition instead of a flat
tile (in a mountain, a west face meeting a south face that turns), that end takes the
other tile's height at its middle once it is resolved; a corner with no run beside it takes
the lowest and highest flat tiles (or resolved transitions' middles) around it. Lines starting with `#` are comments; a line `deck:` starts
a second grid, a surface over the ground (a bridge), with `.` where there is none.

`HeightMap` (`bridge/HeightMap.cs`) loads the loaded layout's file (the layout is named
from its address by the `*_Layout` symbols, `EmeraldData.LayoutName`) and gives a tile's
token, a transition's run (`Span`), the height anywhere on the map (`At`: smooth across
transitions, for people), and the deck. Beyond the map it takes the nearest edge tile's
height. A layout without a file, or with one of the wrong size, gets flat tiles at its
elevations (`(elevation − 3) / 2`, 0 and 15 on the ground), as the views drew it before.

`tools/heights.py` keeps the files honest. It checks each one against the decomp (walkable
neighbours at different heights with no transition between them, a ledge that isn't a
transition rising 0.5 away from its drop, a transition with no flat tile at an end,
walkable neighbours the game puts at different elevations, connected maps meeting at
different heights; a step between walkable neighbours the game puts at different elevations
is a sheer drop, not an error) and draws a preview of the game beside its heights; `--seed` writes a
first guess for a layout with no file, never over one:

```bash
python3 tools/heights.py pokeemerald                                     # check every height map
python3 tools/heights.py pokeemerald Route104 --seed --preview /tmp/h    # a first guess, to edit
python3 tools/map_html.py pokeemerald Route116 -o /tmp/m                # a page to inspect it in
```

`tools/map_html.py` writes one self-contained HTML page per layout: the game's rendering under
layers to turn on and off (the height map, metatile ids, coordinates, ground and object
classes per quadrant, collision, elevation, behaviours, what the seeder makes of each tile,
the check's errors, a grid), with an opacity slider, zoom, and everything about the tile under
the mouse in a corner.

The seed solves connected maps together so they meet at one height: ledges rise 0.5;
where a ledge's two sides are still joined around it, its line carries on as a walkable
slope through the next walkable tiles with ground in front and behind (past trees, to the
map's edge, water, rock, another transition or ground the game's elevations keep apart);
water lies at its lowest shore, and ground at its edge reached over it at the water's
height; everything else takes the height of the nearest walkable tile (not across a cliff,
below: trees on top of one take the height up there). Walkable areas are split where the
game's elevations keep neighbours apart (both on a layer, 2 to 14, not the same: Route
115's grass above its beach). A cliff one tile wide that the rules give a straight rise,
between ground that isn't rock (Route 115's coast, 0x088), puts its high side 1 above its
low side, and a run of walkable tiles across a face row with faces at both ends and ground
north and south (stairs down the cliff, 0x0AF/0x0CF) rises 1 the way those faces do. Those
are solved first, then shores, then ledges, so where the map's drawing disagrees with itself
a ledge gives way. Water on all sides of rocks standing in it is one water (boulders on a
diagonal part Route 115's bay from the open sea though no tile of one touches the other).
An area reached from nowhere (Rustboro's strips of grass between the town's railing and its
sea cliff) takes the height of the nearest solved area across what blocks it (not across
water, a cliff or a transition), one area at a time, nearest first, and its edges carry
that on (the sea a level below the cliff). A cliff the rules give a rise that nothing else
made a transition (a map without terraces) rises where the ground behind it is above the
ground in front: Rustboro's coast, General's 0x17A rising east and 0x175 its outer corner,
which Route 104 also draws as rocks in the sea. A ledge line that would leave the foot of a mountain (an area beside rock
joined to a terrace's top) half a level off is local too, one line at a time, the one that
puts the most feet on whole levels: the area keeps the height in front of it, so the
mountain's terraces stand on whole levels. Ledge lines that leave areas missing their
seams (two neighbours that disagree) are made local the same way, the one that misses
least first. A ledge that gives way, or is local, keeps its
rise as a mound: the ground right behind it is 0.5 above the ground in front, sloping back
down to its area around it (outer and inner corners at its ends). Where that ground is
another ledge's (two ledges meeting in an L), the ground in front is a dip 0.5 below the
ground behind instead, and where both are, the ledge is flat and the check names it. A slope
carrying a ledge on turns round where its areas came out the other way, and slopes that end
up rising nowhere are flat. It's a first guess: Route 102's needed two tiles fixed by hand. Rock drawn as terraces seen from the south (Route 103's mountain) is
raised from the tile classes: a blocked tile that shows rock is a rock face, unless it is a
terrace's level top (the rules' `heights.rock_top` tiles, in
`tools/tile_classes/bpee.json`). Each connected top stands above the highest thing
straight south of it through faces (the ground at the foot, or a lower top), one level per
row of south face or outer corner rising north between them (a face two rows tall rises
2; a diagonal staircase climbs one per outer corner; inner corners and side faces don't
count), and at least 1 above the foot of every side face rising towards it. Faces rise the way the rules'
`heights.rock_face` says per metatile (west faces rise east, east faces west, and the
outer and inner corners between them and the south faces), else north. A face that doesn't
resolve to a rise is flat at the height of the flat beside it; where an edge face's run
ends on a face inside the rock (a diagonal staircase of faces with no level tops between
them), the inner one goes flat first, so the edge keeps its rise. A walk south that goes
down along a west or east face (two in a row) doesn't count: the top it reaches is beside
the face. A top with nothing below it, at the foot of a side face rising to a known top (a
mountain's east side stepping down to the map's edge), is one level below that top.
Plateaus walked on (Route 116's) are tops like blocked ones, and a walkable gap in a south
face (one tile wide or more) with a top north of it, or more stairs (a flight two rows
long), climbs with the face (stairs, 0x0AF). Walkable tiles the rules give a face's rise
are slopes up it (Route 115's 0x233), a door into the rock is part of the face it is in
(Route 115's cave, a row of its south face), and a thing standing on a top (a sign) is at
the top's height. Tops can also be given by
metatile (`heights.rock_top_metatiles`: tops edged with rock, or with a rock on them). A top
drawn with a rock lip along its north edge (`heights.rock_lip`'s top-layer tiles: 0x0B6,
0x0BE, 0x069) is a level above what is north of it: the drop there is hidden from the game's
camera, so the height map has it as a sheer step between two flat tiles (allowed where they
aren't walked on; the 3D view's ground blocks reach down to it, a rock wall). A lip whose
drop isn't only north names its edges in `heights.lip_edges` (0x0BF, a corner: north and
east), and `heights.rock_lip_metatiles` names lips drawn in the bottom layer (Fallarbor's
0x23C, the north rim of Route 115's terraces). Route 116's
diagonal staircase of terraces is lips. A walk south over a face rising south doesn't count.
Walkable metatiles of level ground drawn with a rock rim along one side are given by
`heights.edge` per the way they rise (General's 0x002, grass with a rim along its north,
and 0x0D3, the rim's west end: north-facing edges, rising south). The tile is flat, at its
area's height; past the rim the ground drops away sheer, so areas don't join across it and
the check allows the step there. The 3D view draws such a drop as rock under the grass. Blocked metatiles drawn as ledges that the behaviors don't mark are given by
`heights.ledge` (Route
116's west-facing ledge 0x085). A ledge carried on as a slope stops at rock. It doesn't know rock bands seen from the
side; `seed()` takes those as given transitions with their rise (Route 104's were given
from its rock band's metatiles, and the heights around them solved).

Done so far: Littleroot, Route 101, Oldale, Route 102, Route 103 and Petalburg, which are
flat apart from ledges and Route 103's mountain (terraces 2 and 3 high, seeded) (Route 101 climbs 1 from Littleroot to Oldale over its two lines of
ledges), and Route 104: its beach and the sea at 0 below a rock side 1 high, with two
stairs up to the plateau, Petalburg's height (and the area behind the plateau's ledge
0.5 above it), and Route 116 (seeded): its mountain's terraces up to 5 above the ground
in front of it, its walked plateaus 1 and 2 up their stairs, a diagonal staircase of lips, the east side stepping down to
the map's edge, and Route 115 (seeded): its mountain's terraces up to 7, its coast a
cliff 1 above the sea with stairs down to the beach, the grass above the southern beach
stepping up over two ledges to the route. There the drawing disagrees with itself (the
northern cliff says the route is 1 above the sea, the southern beach's stairs and ledges
say 2), so the short ledge at x=15 has a dip in front of it; the ledge at x=29 under the
mountain's east side is a mound, so that side stands on the route's level. Rustboro City
(seeded) is flat at 1, Route 104's north end, with its sea at 0 below the coast's cliff;
Route 116 and Route 115 were moved up as a whole (1 and 2.5) to meet it. Route 115's sea
doesn't yet: the seams say it is at Rustboro's sea level, 0, while Route 115's beach,
which meets that sea, is 1.5 above where its ledges bring the path into town (the check
names it). The deck is read but
not drawn yet.

## Data

`bridge/data/bpee.json` is generated by `tools/gen_emerald_data.py` from the pret
decomp and the `pokeemerald.sym` that pret publishes on its `symbols` branch. It holds
only addresses, enum values, map and object names, and the text encoding. Every map tileset
(`gTileset_*`) is among the symbols, so a layout's tilesets can be named.
Every map layout (`*_Layout`) is too, so the loaded layout can be named for its height map.
`bridge/data/tiles_bpee.json` (tile classes, above) is generated by
`tools/gen_tile_classes.py` from the same checkout. The height maps
(`bridge/data/heights/`) are not generated: they are kept by hand. Struct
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
   save dialog (`SCREEN`) and flashed the GBA screen for a frame. After a save it still holds
   `SaveCallback` on that frame, which must read as the menu, not the dialog.
9. Choosing an item: that `gMenuCallback` holds the item's callback from `sStartMenuItems`
   (with the Thumb bit) until it runs, e.g. one frame of `StartMenuExitCallback` for EXIT.
10. Battle transitions: that `Task_BattleTransition`'s `data[0]` stays 0-1 through the grey
    flashes and passes 2 the frame the main effect starts, and that the intro task's
    `tBlend` (`data[7]`) follows the flash. Trainer battles start the same way
    (`BattleSetup_StartTrainerBattle` → `CreateBattleStartTask`). That mGBA's `io` block
    holds the DMA and video registers as written (its source says so; not yet seen on a
    ROM), and that `FieldComposite` matches the GBA screen in each kind of transition: wild
    (Slice, White Bars, Clockwise Wipe, Grid Squares, Blur, Wave, Ripple), trainer (Pokéball
    trail, Angled Wipes, Shuffle, Big Pokéball, Swirl), mugshots (Elite Four, Champion),
    Aqua/Magma, the legendaries and the Frontier.
11. The save dialog: that `sSaveDialogCallback` holds the step functions with the Thumb bit,
    that its text is printer 0 printing `gStringVar4` in the dialogue frame, and that the
    info window's counts match the GBA's (badges, Pokédex, time).

Run `bridge.tests` with `EMERALD_ROM` (and `EMERALD_STATE`) set (`RomTests.cs`), and
compare the Godot client's status panel with the GBA screen beside it.

## Not done yet

- Battle intents and the screens behind the start menu (bag, party…). These currently use
  the SCREEN fallback.
- Multichoice option labels (only the cursor and count are read).
- Sprite-level interpolation data for NPCs (the client gets tiles plus a `moving` flag).
- Audio in the host.
- Real art for the 3D layer (`godot/src/World3D.cs` uses placeholder shapes).
