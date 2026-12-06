# Godot client (C#)

The game client for the Emerald bridge. It runs the real game in-process and shows it
as a simple 2D top-down view, with an optional 3D layer on top. Godot 4.7.2 (.NET build),
C#, Compatibility (OpenGL) renderer.

![2D view](godot-2d.png)
![3D layer with the 2D view as a minimap](godot-3d.png)

## Layout

```
bridge/          Emerald.Bridge (no Godot dependency)
  Core.cs          P/Invoke over host/libgbahost.so (libmgba), ICore interface
  EmeraldData.cs   symbols/constants (embeds data/bpee.json)
  Snapshot.cs      memory -> Snapshot (mode, player, NPCs, text, menu, battle)
  MapGrid.cs       live map grid (collision, elevation, behavior, border block)
  MapFeatures.cs   trees, flowers, signs, tall grass, buildings and ledges, as the views dress them
  ObjectMap.cs     the objects on the map, from their tiles: kind, tiles, footprint (by collision), door
  TileClasses.cs   what each metatile shows, per 8x8 tile (embeds data/tiles_bpee.json)
  GroundMap.cs     the map's ground at half-tile resolution: grass, path, dirt, water...
  HeightMap.cs     how high each tile is (embeds data/heights/, a hand-kept file per layout)
  Controller.cs    intents -> buttons (closed loop)
  Events.cs        snapshot diff -> events
  EmeraldHost.cs   frame-locked loop
  FakeEmerald.cs   ROM-free stand-in (tests, demo)
bridge.tests/    xUnit tests (fake game, real core on the test ROM, real-ROM checks)
godot/           the Godot project
  src/GameSession.cs   owns the emulator; one GBA frame per physics tick (60 Hz)
  src/Presentation.cs  shared visual state: interpolated positions between tiles
  src/MapView2D.cs     the simple 2D view (also used as the minimap)
  src/World3D.cs       the optional 3D layer
  src/CharacterModel.cs  an animated character (Idle / Walk / Run): the player and NPCs
  src/Characters.cs    which character model and colours stand in for which GBA sprite
  assets/overworld/    our trees, flower beds, signs and ledges (built by tools/blender/overworld/)
  assets/kenney_nature/  Kenney Nature Kit models (CC0): tall grass and grass tufts
  assets/quaternius_characters/  Quaternius animated characters (CC0): player and NPCs
  assets/littleroot/   Littleroot's house and Professor Birch's lab (tools/blender/littleroot_house.py,
                       tools/blender/overworld/birch_lab.py)
  assets/interior/     interior furniture and room shells (built by tools/blender/interior/pieces/)
  assets/interior/rooms/  where each map's pieces stand (written by tools/blender/interior/room.py)
  src/GbaScreen.cs     the GBA's own screen (side panel; full-size in SCREEN mode)
  src/GameWindow.cs    shared by the game's windows: font, sizes, frame, a list of choices
  src/DialogueBox.cs   the game's dialogue in the client's own message box
  src/StartMenu.cs     the game's start menu
  src/SaveInfoWindow.cs the save dialog's info window (location, player, badges, Pokédex, time)
  src/BattleTransitionOverlay.cs  a battle transition's main effect over the stage (shader)
  src/WindowStyle.cs   window frame styles per game, and drawing them
  assets/fonts/        Nunito (SIL OFL), the dialogue font
  assets/ui/           window styles per game (written by tools/gen_window_styles.py)
  src/Hud.cs           status text
  src/Main.cs          builds the UI, switches views, command line
```

## How the views fit together

```
GameSession._PhysicsProcess (60 Hz)
    Host.Step(raw keys)            -> one GBA frame, Snapshot, events
    Presentation.Update(result)    -> per-object tracks: from/to tile, start frame, duration
views (_Process, any frame rate)
    MapView2D / World3D read Presentation.Tracks[i].At(RenderFrame) and Host.Grid
    keyboard -> raw GBA input (movement); right-click on an adjacent NPC -> Intent.Interact
```

Views never touch the emulator or keep game state. `Presentation` is the only
client-side state and it's purely visual: it turns tile changes into smooth movement
timed to the game's step lengths (16 frames walking, 8 running, 32 for a ledge jump).
A ledge jump is the step an object takes while it reports `Jumping`: it goes on to the
landing tile, a tile past the one the game moves it to first.
Whether the player's step is a run comes from the snapshot's `Player.Running` (the game's
`PLAYER_AVATAR_FLAG_DASH`), not from B being held: the game walks where running isn't
allowed, indoors for one.
Any new view, such as real 3D models, reads the same tracks, so all views always agree.

Changing maps is drawn the way the GBA shows it:

- Walking across a connection keeps going: the snapshot says how the coordinates moved
  (`MapShift`), `Presentation` moves its tracks by as much, and the step that crossed
  carries on while the world is rebuilt around the player.
- A warp fades out and in: `Main` mirrors the game's screen fade (`Snapshot.Fade`) with an
  overlay over the stage, the views and the minimap. While the new map loads,
  `Presentation` keeps the last tracks (the screen is black), and snaps to the new map's
  people once it runs; the grid arrives in the same frame, so the world is rebuilt behind
  the black and fades in.
- A battle starts in the client's own view: the bridge keeps the field through the
  transition's grey flashes (drawn by the same fade overlay). Then, whatever the main
  effect, `BattleTransitionOverlay` redoes what the game's screen does to the field
  (`Snapshot.FieldComposite`) over the stage with a shader: each game pixel's piece of the
  stage's picture moved to where the game takes it from (in flat blocks for mosaic),
  brightened or faded as the game does, and the game's own pixels where it covers the field
  (Pokéballs, mugshots, black). The game screen is stretched over the stage. So the 2D or 3D
  view stays until the screen goes dark, and the GBA screen takes over for the battle.
- People the game hides (the player in a doorway) are hidden (`Track.Visible`).

To add 3D content, work in `World3D`: tiles come from `MapGrid` (rebuilt when
`Host.GridVersion` changes, i.e. on map load or a runtime tile change), and people come
from `Presentation.Tracks` (`GfxId` says which character).

## Dialogue

![The dialogue box and a yes/no menu in 3D](godot-dialogue.png)

While the game shows a message, `DialogueBox` draws it over the stage (2D and 3D) instead
of leaving it to the small GBA screen: `Snapshot.Text.Box()`, the page the game is printing,
so the text types out at the game's own speed, pages turn when the game turns them and
scrolled lines move up. It uses Nunito (a rounded sans, `assets/fonts/`, weight 650) at a
size that follows the window, with the GBA's light drop shadow. When there's more text, the
game's down arrow bobs just after the last character on the page, where the game's text
printer stopped, while it waits for A: red with a dark outline, in the
shape and colours of `graphics/fonts/down_arrow.png`. The last page waits without it, as on
the GBA. A yes/no menu gets its own box above
it with the cursor. Clicking the box sends `AdvanceText`, clicking YES or NO sends `Choose`;
the keyboard (Z, Space, 0-9) works as before. The yes/no box is a menu, so it has the menu
frame, as on the GBA (see below). Multichoice menus don't have their options in
the snapshot yet, so they stay on the GBA screen.

### Window styles

The frames are drawn smooth, as rounded bands, but their colours and band widths come from
the game's own frame graphics, so each looks like its GBA original. Games let the player
pick a frame (Emerald's Options: FRAME, Type 1-20; FireRed/LeafGreen have one too), and
they differ in what it changes. So the styles are per-game data,
`assets/ui/windows_<game code>.json`, written by `tools/gen_window_styles.py` from the
decomp's `graphics/text_window/`:

- `styles`: one per frame (`frame_1` ... `frame_20`) plus any fixed ones (`message_box`):
  bands from the outside in with their colour and width in GBA pixels on the side and
  top edges, the page colour, and the text and shadow colours and the down arrow's fill and outline.
- `dialogue` and `menus`: which style each kind of window uses, a style name or `"frame"`
  for the player's choice. In Emerald the dialogue box is always the message box frame
  (`DrawDialogueFrame`) and the choice styles menus and yes/no boxes (`DrawStdWindowFrame`);
  a game whose choice styles its dialogue box says `"dialogue": "frame"`.

Each window the client draws asks for the kind the game gives it (`GameWindow.Kind`): the
dialogue box is `Dialogue`; its yes/no box, the start menu and the save info window are
`Menu`, so in Emerald they follow the FRAME option as on the GBA.
`WindowStyles.For(kind, frame)` picks the style; the frame is `Snapshot.WindowFrame` (read
from the save's options), or `--window-frame N` to force one. `WindowStyle.Draw` paints any
style into a rectangle, so native menus can reuse it. To support another game, generate
its file the same way; without one, windows use a plain fallback frame.

To regenerate (needs Pillow and a pokeemerald checkout):

```bash
python3 tools/gen_window_styles.py pokeemerald
```

## Start menu

![The start menu in 3D](godot-start-menu.png)

In `MENU` mode (the start menu is open), the world stays on the stage, frozen as the game
freezes it, and `StartMenu` draws the menu in the top-right corner where the GBA has it: the
items the game built (`Snapshot.Menu.Items`, with the player's name) and its cursor, in the
same frame as the dialogue box. The keyboard drives the game's own menu (Enter opens and
closes it, arrows, Z, X); clicking an item sends `Choose`. SAVE stays on the stage: its
question and messages are in `DialogueBox`, with the yes/no menu, and `SaveInfoWindow` draws
the info window (`Snapshot.SaveInfo`) in the top-left corner, all in the same frame. What
the other items open (bag, party, Pokédex…) still shows on the GBA screen. Coming back, the stage goes black
while the field is rebuilt and then fades in with the menu already drawn (the snapshot keeps
the menu through the fade), as on the GBA, rather than flashing the GBA screen and then the
menu. In the demo, Enter opens the menu, BAG opens a stand-in bag screen (B to leave), and
SAVE runs the save dialog, and EXIT or X closes it; the fake has no screens behind the
other items.

## Characters

In 3D the player and the people of Littleroot are rigged, animated characters from
Quaternius's
[Ultimate Animated Character Pack](https://quaternius.com/packs/ultimatedanimatedcharacter.html)
(CC0, `assets/quaternius_characters/`). The player is `Casual2_Male` for the boy and
`Casual_Female` for the girl, picked from `gPlayerAvatar.gender` in the save.

NPCs get a model by their sprite (`OBJ_EVENT_GFX_*`), so a character looks the same
wherever the game uses that sprite. `Characters.cs` holds the table; each entry names a
model file, colours per material (the pack's skin is near-black in this export, so every
entry sets it), a height in tiles (the player is 1.5, adults ~1.65-1.75, children ~1.1)
and an optional sideways stretch for a heavier build. It covers everyone who appears in
Littleroot Town, both houses and Professor Birch's lab:

| Sprite | Who | Model |
|---|---|---|
| `RIVAL_BRENDAN_NORMAL`, `BRENDAN_NORMAL` | the rival (or player) Brendan | `Casual2_Male` |
| `RIVAL_MAY_NORMAL`, `MAY_NORMAL` | the rival (or player) May | `Casual_Female` |
| `MOM` | the player's mom | `Casual2_Female` |
| `WOMAN_4` | the rival's mom | `Casual3_Female` |
| `NORMAN` | Dad | `Suit_Male` |
| `NINJA_BOY` | the rival's sibling | `Ninja_Male` (child height) |
| `PROF_BIRCH` | Professor Birch | `Doctor_Male_Old` |
| `SCIENTIST_1` | Birch's aide | `Doctor_Male_Young` |
| `TWIN` | the little girl in town | `Casual3_Female` (child height) |
| `FAT_MAN` | the man in town | `Casual_Bald` (wider) |
| `BOY_2` | the boy in town | `Casual_Male` (child height) |

Other sprites (Pokémon such as the movers' Vigoroth, item balls, dolls, the truck, and
people from later towns) are still capsules: purple for NPCs, orange for trainers. To give
another sprite a look, add a line to `Characters.ByGfx`; the GLBs are binary conversions
of the pack's glTF files, and any other model from the pack can be dropped in the same way.

The animation follows the real movement, not the keyboard. Each object's `Presentation`
track says when a step started and how long it lasts, so `CharacterModel` plays `Walk`
during a 16-frame step, `Run` during an 8-frame step and `Jump` during a ledge hop, with
playback speed matched to the step length. It returns to `Idle` once the character has
stood still for 4 frames, so back-to-back steps don't flicker, and NPCs start their idle
loop at random points so a crowd doesn't breathe in unison. The body turns smoothly
toward the facing direction. The status panel shows the player's animation (`anim Walk`).

`--player-model NAME` forces another model from that folder for the player, and
`--gender 1` starts the demo as the girl. The demo town uses Littleroot's own sprites
(Mom, the twin, the boy, the man and Professor Birch), so it shows their models.

## Ground

The floor under the props shows the map's ground (`GroundMap`, see the bridge doc's "Tile
classes"): each tile is four half-tile blocks, coloured by what the GBA tile there shows,
so Oldale's and Route 101's paths and the dirt before Littleroot's doors keep their shape.
Tall grass and flowers stand on grass; their models are props. Rock, boards (piers,
bridges) and stone (stairs, paving) have colours too. The colours are `World3D.GroundColours`; the margin beyond the map is drawn
darker. Where the ground isn't known (a tileset without classes, such as indoor maps), the
tile gets the plain floor block as before.

## Nature props

`MapFeatures.Find` (bridge) says where trees, flower beds, signs and tall grass are: the
objects the tile classifier finds (`ObjectMap`, see the bridge doc's "Objects"), and tall
grass from the tile behaviors.
Outside the map the game draws the layout's 2x2 border block, which for most towns is
forest, so trees are placed there too and the town sits in a forest rather than a void.

`World3D` dresses those features with our own models of the General tileset's sprites
(`assets/overworld/`, built from code by `tools/blender/overworld/`), and grass with models
from the [Kenney Nature Kit](https://kenney.nl/assets/nature-kit) (CC0, `assets/kenney_nature/`):

| Feature | Model |
|---|---|
| tree (2x2 tiles) | `nature/tree` or `nature/tree_b` (picked per tree), between its two trunk tiles, at 0.97 ± 0.05 of its modelled size and any turn |
| forest (Route 104's woods, a tree per tile) | the same tree models at 0.6 ± 0.05, on the tile |

Route 104's other objects (its fence, boulders, the flower shop and Mr. Briney's cottage)
are found but have no models yet: they are still wall boxes.
| flower bed | `overworld/flowers`, one clump per tile, any turn |
| sign | `overworld/sign`, facing south |
| tall grass | `kenney_nature/grass_large`, `kenney_nature/plant_bush` |
| plain grass | occasional `kenney_nature/grass` tufts |

Each model's mesh (the first mesh in its GLB) goes into one MultiMesh, so hundreds of trees
and flowers are a few draw calls, one per material. Rotation, scale and offset come from a
hash of the tile, so the town looks the same every time.

To try other models, drop GLB files into `assets/` and change the model names (paths under
`assets/`) at the top of the prop section in `World3D.cs`.

## Ledges

Ledges (the one-way ridges you can jump down but not climb) come from `bridge/Ledges.cs`,
which `MapFeatures.Find` calls. It needs only the tiles' behaviors, not a tileset's
metatile ids: `MB_JUMP_SOUTH` and the other three are the ridge itself, and
`MB_JUMP_SOUTHEAST` and the others are its outside corners (they can't be jumped). An
inside corner, where a ridge turns back around the low ground (Route 101's `0x06E`), is a
plain blocked tile, so it is recognised by the two ridges that run into it. Each ledge
tile becomes a `FeatureKind.Ledge` with the way it drops (`Facing`) and which piece of
the ridge it is (`LedgeShape`: a straight run, its left or right end seen from below, a
ledge one tile long, an outer or an inner corner), read from which neighbours it joins.

`World3D` places one piece of a kit per ledge tile (`assets/overworld/ledges.glb`, one mesh
per shape, batched like the props) and turns it to the drop. A ledge is a step of half a
tile in the height maps (see "Heights" below), so the high side's ground really is higher:
the piece stands on the low side and is stretched to the ledge's rise. The pieces are one
cross-section swept along the ridge line, shaped as the edge of the step, the way the GBA
draws a ledge: the grass of the high side runs level to a rock lip, a steep mauve rock face
drops to the low side, and a soft shadow lies on the ground below it. As on the GBA, the
ledge runs through the half of the tile it drops to, so the piece's grass covers the high
ground from its lip back to the tile's middle, where the raised ground takes over. A
ledge's ends stop in a cut at the tile's edge. Each piece holds whole repeats of the rock's bumps and texture, so the
pieces join without a seam. The shadow is a see-through black, so it darkens whatever
ground it lies on and overlapping shadows at a corner don't fight. A ledge hop peaks at
3/4 of a tile (`HopHeight`, as on the GBA), which clears the lip. The kit is built from
code:

```bash
blender -b --factory-startup -P tools/blender/overworld/ledges.py    # writes assets/overworld/ledges.glb
blender -b --factory-startup -P tools/blender/overworld/ledges_preview.py -- /tmp/ledges --layout route101
make godot GODOT=godot
```

See `tools/blender/overworld/README.md`. In the demo, Route 101 (north of the town) has the
real route's two ledges and its height map: walk up the slope beside the lower one and
jump down it from above.

## Heights

The ground's height comes from the map's height map (`HeightMap`, see the bridge doc's
"Heights"): a hand-kept file per layout, or the game's elevations where there is none.
`GroundFloor` draws each half-tile as a block whose top is at that height and which reaches
down to the lowest ground around the tile, so a step shows no gap. Over a walkable
transition (a slope, stairs) the block is sheared so its top follows the slope; a ledge (or
a blocked transition, a rock side) is a step instead, each half-tile level at the height of
its side. Trees, flowers, signs and buildings stand on the height of their tile (a tree on
the lower of its trunk tiles), and people on `HeightMap.At` under them, which is smooth
across transitions: they walk up a slope, and a ledge hop goes from the high side down to
the low one. A rock side (a blocked transition that isn't a ledge) gets no wall box: for
now it is a step of rock-coloured blocks, until it has models of its own. Nor does other
blocked rock (a terrace's top): its ground block, rock-coloured, is the rock; boulders and
rocks lying on a top (`rock`) keep their wall box until they have models. Level ground
above a sheer drop of 0.5 or more to other ground (grass with a rock rim along its edge,
General's 0x002; a terrace's lip) is a thin cap of its ground over a body of rock, so the
drop shows as a rock face; a bank above water stays ground. `--pitch 35`
tilts the camera lower, which shows the heights better than the game's view. Rock sides,
stairs and bridges (the deck) are drawn properly next.

## Buildings

Littleroot's two houses and Professor Birch's lab are models of their own
(`assets/littleroot/littleroot_house.glb`, `assets/littleroot/birch_lab.glb`); other
buildings are still boxes. `MapFeatures` gets a building from the object layer: its
kind (a 5x5 Littleroot house, the 7x5 lab), the walls it stands on (its footprint, from the
collision) and its door, which on the left makes it May's house, Brendan's mirror image.
The sign beside each door is an ordinary sign, as in the game, so it gets the sign model
like any other. `World3D` stands the model on the building rows (the top row is roof the
player walks behind, as on the GBA), mirrors it for May's house, and draws no boxes on
the building's tiles. The demo town stamps the real metatiles (`FakeBlocks`), so it shows
both houses and the lab where the real town has them (the lab two rows higher).

The model is built entirely from code in Blender (4.5 LTS), so they can be changed and
rebuilt without editing meshes by hand:

```bash
blender -b --factory-startup -P tools/blender/littleroot_house.py     # writes assets/littleroot/littleroot_house.glb
blender -b --factory-startup -P tools/blender/preview.py -- /tmp/preview   # renders it for review
make godot GODOT=godot                                                 # import into the project
```

One unit is one tile; the house's origin is the middle of its footprint at ground level
and its front faces south (+Z). The lab is built the same way by
`tools/blender/overworld/birch_lab.py` and previewed with `tools/blender/interior/preview.py
--outdoor` (see `tools/blender/overworld/README.md`). `preview.py` renders the game's camera angle, a front
elevation and three other views on a tile grid with the player model for scale.
`World3D`'s light makes surfaces much brighter than their base colour, so the script
scales the exported colours by `GAME_EXPOSURE` (0.5, in linear space) to make the house
look in the game as it does in the preview, and `preview.py` divides its light by the
same factor. Materials are single-sided: the meshes are closed, and Godot needs that to
light the mirrored house correctly.

## Rooms

Interiors with a room file are drawn as furniture models instead of tile boxes. A room file
is `assets/interior/rooms/<MAP>.json`, named by the bridge's map name (for example
`LITTLEROOT_TOWN_BRENDANS_HOUSE_2F`). It lists the pieces (`assets/interior/<name>.glb`)
with their position in map coordinates (tile (x, y) spans [x, x+1] x [y, y+1], as for the
tiles) and their turn about Y. When the grid is rebuilt, `World3D` looks for the map's
room file. If there is one, it places the pieces, draws no tile boxes and makes the
background black (the dark around a room). The light is the same indoors and out: at
`World3D`'s sun and ambient levels, the floor and rug of Brendan's room and the lab's roof
and trees outside come out close to the GBA's colours. A piece may have a uniform `scale`.
If the room file has a `floor_shade` (an image and the floor's rectangle), `World3D`
multiplies the floor by it: contact shadows and wear baked in Blender, as the GBA draws
shadows into its floor tiles, since the Compatibility renderer has no ambient occlusion.
The collision, warps and people still come from the game as everywhere else.

The room files are written by the interior tooling, not by hand:

```bash
blender -b --factory-startup -P tools/blender/interior/room.py -- \
    tools/blender/interior/rooms/brendans_house_2f.json /tmp/room --views none --game
```

See `tools/blender/interior/README.md`. The pieces' textures are embedded in the GLBs;
Godot extracts copies next to them on import, which are not committed. In the demo, the
stairs at the top right of Brendan's house (stand on them and walk up) lead to his room.

## Running

```bash
sudo apt install libmgba-dev dotnet-sdk-8.0     # plus Godot 4.7.2 .NET from godotengine.org
make host                                       # host/libgbahost.so
make csharp-test                                # xUnit
godot --path godot                              # the demo (fake game, no ROM)
godot --path godot -- --rom /path/emerald.gba --save /path/emerald.sav
```

Arguments after `--`:

| Argument | |
|---|---|
| `--rom PATH` | Pokémon Emerald (US). Without it, the built-in demo runs. |
| `--save PATH` | battery save (created if missing) |
| `--state PATH` | savestate loaded at start; F5/F9 save/load it (default: next to the ROM) |
| `--3d` | start in the 3D view |
| `--zoom F` | 3D camera distance (1 = frames the same 15×10 tiles as the GBA screen; the mouse wheel changes it too) |
| `--pitch DEG` | 3D camera tilt below the horizon (60 by default; lower shows the heights better) |
| `--window-frame N` | draw windows with frame N (Emerald: 1-20) instead of the one chosen in the game's options |
| `--player-model NAME` | use another character from `assets/quaternius_characters/` |
| `--gender 0\|1` | demo only: play as the boy (0) or the girl (1) |
| `--intents "hold:right,40;hold:up+b,16;interact:1;text;choose:0;wait:60;view3d"` | scripted input in order: `hold:` holds buttons like the keyboard, the rest are intents (scripting, tests) |
| `--frames N --screenshot PATH` | quit after N frames, saving a screenshot |

Controls: arrows move (hold X to run), Z is A, X is B, Enter is Start, Backspace is
Select, A/S are L/R, all passed straight to the game. Right-click an NPC or tile next to
the player to talk to it, Space advances text, 0–9 answers a menu, Tab toggles 4× speed,
F3 switches 2D/3D, and the mouse wheel zooms the 3D camera.

Headless screenshot (as used for the images above):

```bash
xvfb-run -a godot --path godot --rendering-driver opengl3 -- --3d --frames 330 \
    --intents "hold:right,40" --screenshot out.png
```

## Status

- Verified here: the bridge tests (against the fake game), and the
  client running against the demo, in 2D and 3D, with keyboard-style movement,
  dialogue, the battle fallback, map connections and the door into Brendan's house (walk
  up into it; inside, walk down on the mat to leave), and the stairs up to Brendan's room,
  with May's house (its mirror image) behind her door, all drawn with their furniture
  models, dialogue and yes/no menus in the client's own message box, and the start menu.
  Birch's lab has its furniture too, but the demo town has no door into it; it was checked
  by starting the demo inside it. The client also loads libgbahost and rejects a
  non-Emerald ROM with a clear message.
- Not verified by me: the client with a real Emerald ROM. `RomTests.cs` runs the
  bridge against one when `EMERALD_ROM` / `EMERALD_STATE` are set.
- Not done: audio, native battle UI and the screens behind the start menu, models for
  buildings outside Littleroot, and models for NPCs outside Littleroot (they are capsules).
