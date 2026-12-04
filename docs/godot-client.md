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
  MapFeatures.cs   trees, flowers, signs, tall grass, houses and shared town buildings found in the grid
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
  assets/kenney_nature/  Kenney Nature Kit models (CC0): trees, flowers, bushes, grass, sign
  assets/quaternius_characters/  Quaternius animated characters (CC0): player and NPCs
  assets/littleroot/   Littleroot's house (built by tools/blender/littleroot_house.py)
  assets/town/         the Pokémon Center, Mart, gym, plain houses, hedges and props shared by Hoenn's towns
                       (built by tools/blender/town/)
  assets/interior/     interior furniture and room shells (built by tools/blender/interior/pieces/)
  assets/interior/rooms/  where each map's pieces stand (written by tools/blender/interior/room.py)
  src/GbaScreen.cs     the GBA's own screen (side panel; full-size in SCREEN mode)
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
- People the game hides (the player in a doorway) are hidden (`Track.Visible`).

To add 3D content, work in `World3D`: tiles come from `MapGrid` (rebuilt when
`Host.GridVersion` changes, i.e. on map load or a runtime tile change), and people come
from `Presentation.Tracks` (`GfxId` says which character).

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

## Nature props

`MapFeatures.Find` (bridge) says where trees, flower beds, signs and tall grass are, from
the metatile ids of the General tileset (the primary tileset of Littleroot and most
outdoor maps; ids were read off the decomp's tileset data) and from tile behaviors.
Outside the map the game draws the layout's 2x2 border block, which for most towns is
forest, so trees are placed there too and the town sits in a forest rather than a void.

`World3D` dresses those features with models from the
[Kenney Nature Kit](https://kenney.nl/assets/nature-kit) (CC0, `assets/kenney_nature/`):

| Feature | Models |
|---|---|
| tree (2x2 tiles) | `tree_oak`, `tree_default`, `tree_detailed`, `tree_fat`, scaled ~2.5x |
| flower bed | `flower_red*`, `flower_yellow*`, `flower_purpleA`, `plant_bushSmall` |
| sign | `sign` |
| tall grass | `grass_large`, `plant_bush` |
| plain grass | occasional `grass` tufts |

Each model's mesh goes into one MultiMesh, so hundreds of trees and flowers are a few
draw calls. Model choice, rotation, scale and offset come from a hash of the tile, so
the town looks the same every time.

To try another pack, drop GLB files into `assets/` and change the model names at the
top of the prop section in `World3D.cs`.

## Buildings

Littleroot's two houses are a model of their own (`assets/littleroot/littleroot_house.glb`);
other buildings are still boxes. `MapFeatures` finds a house by its whole 5x5 block of
metatiles, copied from the decomp's Littleroot layout (`HouseDoorRight` for Brendan's,
`HouseDoorLeft` for May's, its mirror image). The sign beside each door is an ordinary
sign, as in the game, so it gets the Kenney sign like any other. `World3D` stands the model on the four building rows
(the row above is roof the player walks behind, as on the GBA), mirrors it for May's
house, and draws no boxes on the house's tiles. The demo town stamps the same metatiles,
so it shows both houses where the real town has them.

The model is built entirely from code in Blender (4.5 LTS), so they can be changed and
rebuilt without editing meshes by hand:

```bash
blender -b --factory-startup -P tools/blender/littleroot_house.py     # writes assets/littleroot/littleroot_house.glb
blender -b --factory-startup -P tools/blender/preview.py -- /tmp/preview   # renders it for review
make godot GODOT=godot                                                 # import into the project
```

One unit is one tile; the house's origin is the middle of its footprint at ground level
and its front faces south (+Z). `preview.py` renders the game's camera angle, a front
elevation and three other views on a tile grid with the player model for scale.
`World3D`'s light makes surfaces much brighter than their base colour, so the script
scales the exported colours by `GAME_EXPOSURE` (0.5, in linear space) to make the house
look in the game as it does in the preview, and `preview.py` divides its light by the
same factor. Materials are single-sided: the meshes are closed, and Godot needs that to
light the mirrored house correctly.

## Towns

The buildings that towns across Hoenn share are models of their own (`assets/town/`, built by
`tools/blender/town/`, see its README). `MapFeatures` finds each by its whole block of
metatiles on the General tileset, so every map that draws one gets the model, not only the map
it was modelled from:

| Building | Block | Model | Found in (checked against all layouts of the decomp) |
|---|---|---|---|
| Pokémon Center | 4 x 4 | `pokemon_center` | Petalburg, Slateport, Mauville, Fortree, Mossdeep, Ever Grande, the Battle Frontier |
| Poké Mart | 4 x 3 | `poke_mart` | the same, plus Oldale, Lavaridge, Verdanturf |
| the gym | 6 x 5 | `petalburg_gym` | Petalburg, Mauville, Mossdeep |
| plain house, 4 wide | 4 x 4, door on either side | `house_4` (mirrored for a right-hand door) | Petalburg, Lavaridge, Routes 111, 117, 119, 123 ... |
| plain house, 5 wide | 5 x 4, window door window | `house_5` | Petalburg, Routes 114, 116 |

A building's model has its origin in the middle of the tiles the player can't walk through
(`BuildingKind.OriginX/Y`, measured from the block's top-left); the block's other tiles, such as
the row of roof the player walks behind, are covered by the model and draw no boxes.
Petalburg's own tileset adds clipped hedges (`hedge_post` on each hedge tile, plus a
`hedge_arm` towards each neighbouring hedge tile, so a hedge is one connected wall), and the
General tileset has the vegetable beds (`vegetable_bed`) and the gym's roadside sign
(`gym_sign`). Those ids are above 512 only for hedges, which is why `MapFeatures` also checks
the map's secondary tileset (`MapGrid.SecondaryTileset`) before it trusts them.

Ground: sand paths (`MapFeatures.IsPathTile`) are drawn sand-coloured, and water lies just
below the ground with a bank of rocks along every side that meets land.

The demo has a second town, Petalburg City, from the decomp's real layout (every metatile,
collision and elevation; the people who stand in it): `godot --path godot -- --demo petalburg --3d`.
`tools/render_map.py` reads a map from the decomp: it renders it the way the GBA draws it (for
reference when modelling), crops buildings, prints metatile blocks, and writes the layout data
the demo loads (`bridge/data/demo_petalburg_city.json`):

```bash
python3 tools/render_map.py /path/to/pokeemerald PetalburgCity /tmp/petalburg \
    --crop gym=11,3,18,10@5 --dump 12,4,6,5 --layout-json bridge/data/demo_petalburg_city.json
```

## Rooms

Interiors with a room file are drawn as furniture models instead of tile boxes. A room file
is `assets/interior/rooms/<MAP>.json`, named by the bridge's map name (for example
`LITTLEROOT_TOWN_BRENDANS_HOUSE_2F`). It lists the pieces (`assets/interior/<name>.glb`)
with their position in map coordinates (tile (x, y) spans [x, x+1] x [y, y+1], as for the
tiles) and their turn about Y. When the grid is rebuilt, `World3D` looks for the map's
room file. If there is one, it places the pieces, draws no tile boxes, makes the background
black (the dark around a room) and dims the sun and ambient light to `IndoorLight`. At
0.55, the floor and rug of Brendan's room come out close to the GBA's colours. The
collision, warps and people still come from the game as everywhere else.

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
| `--player-model NAME` | use another character from `assets/quaternius_characters/` |
| `--gender 0\|1` | demo only: play as the boy (0) or the girl (1) |
| `--demo littleroot\|petalburg` | demo only: which town (default Littleroot) |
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
  drawn with its furniture models. The client also loads libgbahost and rejects a
  non-Emerald ROM with a clear message. Petalburg City (`--demo petalburg`) runs in 3D with
  the real decomp layout and collision; its buildings and props were checked against
  renders of the decomp map (`docs/godot-petalburg.png`).
- Not verified by me: the client with a real Emerald ROM. `RomTests.cs` runs the
  bridge against one when `EMERALD_ROM` / `EMERALD_STATE` are set.
- Not done: audio, native battle/menu UI, models for buildings other than Littleroot's
  house and the Petalburg set (Pokémon Center, Mart, gym, plain houses), and models for NPCs
  outside Littleroot (they are capsules). Roofs and walls may want a colour tweak once seen
  against a real ROM's lighting; the models' colours are scaled by `GAME_EXPOSURE` to match
  the Littleroot house.
