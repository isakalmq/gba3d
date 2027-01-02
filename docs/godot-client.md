# Godot client

The game client for the Emerald bridge. It runs the real game in-process and shows it
as a 3D view by default, with a simple 2D top-down view to switch to (`--2d`, F3). The
GBA screen sits under the view (the portrait layout) unless `--landscape` puts it beside. Godot 4.7.2, C++20 as a
GDExtension (godot-cpp, built against the 4.7 API), Compatibility (OpenGL) renderer. It
links the bridge (`native/src`) and the emulator host in directly, so a snapshot is the
bridge's own C++ struct.

![2D view](godot-2d.png)
![3D layer with the 2D view as a minimap](godot-3d.png)

## Layout

```
native/          the bridge in C++, with the libmgba host and the game data: a static library; see the README
client/          the client (C++, a GDExtension): make client builds godot/bin/libgba3d_client.so
  CMakeLists.txt     fetches godot-cpp at a pinned commit; adds native/ for the bridge
  src/game_session.*   owns the emulator and the bridge's Host; one GBA frame per physics tick (60 Hz)
  src/presentation.*   shared visual state: interpolated positions between tiles
  src/floats.*         how what floats gives under the player (Pacifidlog's logs), part of Presentation
  src/bursts.*         where water, dust and leaves fly up (Snapshot::effects), part of Presentation
  src/map_view_2d.*    the simple 2D view (also used as the minimap)
  src/world_view_3d.*  the optional 3D layer (WorldView3D: Godot has a World3D of its own): the camera,
                       when to rebuild the map, and the parts below
  src/world_terrain.*  its ground, cliffs and water: the terrain mesh and the materials
  src/world_props.*    what stands on the ground: batches of props, buildings, floating logs
  src/world_people.*   the player, the NPCs, what they ride and Fly's bird
  src/world_ground.*   how high people stand anywhere on the map, without Godot
  src/world_rooms.*    rooms modelled piece by piece
  src/world_doors.*    the doors of placed models
  src/world_marks.*    footprints, tire tracks and ripples
  src/world_particles.*  what flies from the bursts; particle_look.* how
  src/world_weather.*  rain and where it lands, ash, sandstorms, fog, bubbles; weather_look.* its looks
  src/world_reflection.*  the people mirrored in still water
  src/world_models.*   loading models, and world_meshes.* the plain meshes and materials
  src/world_plan.*     what the 3D layer builds for a map, without Godot (tested in client/tests)
  src/world_lighting.*  daylight, rooms, painted materials and contact shadows
  src/map_renderer.*   renders maps offline with WorldView3D for the map viewer (--render-maps)
  src/character_model.*  an animated character (Idle / Walk / Run): the player and NPCs
  src/characters.*     which character model and colours stand in for which GBA sprite
  src/gba_screen.*     the GBA's own screen (side panel; full-size in SCREEN mode)
  src/game_window.*    shared by the game's windows: font, sizes, frame, a list of choices
  src/dialogue_box.*   the game's dialogue in the client's own message box
  src/start_menu.*     the game's start menu
  src/list_menu.*      the other list menus over the field: multichoices, the PC's menus
  src/save_info_window.*  the save dialog's info window (location, player, badges, Pokédex, time)
  src/map_name_popup.*  the location's name, slid in at the top left on entering a map
  src/battle_transition_overlay.*  a battle transition's main effect over the stage (shader)
  src/window_style.*   window frame styles per game, and drawing them
  src/button_input.*   the player's buttons from every device (keyboard, gamepads, touch, scripts)
  src/touch_controls.*  the GBA's buttons on screen, for touch screens
  src/rom_launcher.*   the start screen of the browser and exported builds: pick the ROM (docs/web.md)
  src/field_move_banner.*  a field move's banner, in the GBA's own pixels, over the stage
  src/shoreline.*      the water's distance to the bank, for curved coasts (see Water)
  src/game_audio.*     the game's sound (see Sound)
  src/text_icons.*     keypad icons in the game's text, drawn as buttons
  src/asset_json.hpp   reading the client's own JSON files into typed values (native/src/decode.hpp)
  src/hud.*            status text
  src/intents.*        describing intents and events for the HUD
  src/main.*           Gba3dMain: builds the UI, switches views, command line
  src/register_types.cpp  registers the classes with Godot
godot/           the Godot project
  Main.tscn            the client's main node (Gba3dMain)
  gba3d.gdextension    loads bin/libgba3d_client.so
  assets/overworld/    our props (flower beds, signs, fences, lamp posts, ledges, stairs...) and buildings
                       (built by tools/blender/overworld/)
  assets/nature/       the trees (tools/blender/nature/)
  assets/characters/   which model stands in for which sprite (looks_bpee.json) and the generated
                       characters (tools/blender/characters/)
  assets/terrain/      the terrain and water shaders
  assets/lighting/     the shared lighting shader includes
  assets/kenney_nature/  Kenney Nature Kit models (CC0): the small tufts on plain grass
  assets/quaternius_characters/  Quaternius animated characters (CC0): player and NPCs
  assets/littleroot/   Littleroot's house and Professor Birch's lab (tools/blender/littleroot_house.py,
                       tools/blender/overworld/birch_lab.py)
  assets/interior/     interior furniture and room shells (built by tools/blender/interior/pieces/)
  assets/interior/rooms/  where each map's pieces stand (written by tools/blender/interior/room.py)
  assets/fonts/        Nunito (SIL OFL), the dialogue font
  assets/ui/           window styles per game (written by tools/gen_window_styles.py)
```

## How the views fit together

```
GameSession::_physics_process (60 Hz)
    Host::step(raw keys)           -> one GBA frame, snapshot, events
    Presentation::update(snapshot) -> per-object tracks: from/to tile, start frame, duration
views (_process, any frame rate)
    MapView2D / WorldView3D read presentation().tracks()[slot].at(render_frame()) and grid()
    ButtonInput: keyboard, gamepads, touch buttons, scripts -> raw GBA input (every frame)
    keyboard shortcuts (Space, 0-9) -> intents
```

While the game's own screen covers the view (battles, full-screen menus), or in the 2D view, the 3D
view is hidden and not drawn (`WorldView3D::on_screen`). It keeps following the game.

Views never touch the emulator or keep game state. `Presentation` is the only
client-side state and it's purely visual: it turns tile changes into smooth movement
timed to the game's step lengths: each object's `step_frames` from the snapshot (16 frames
walking, 8 running, 8 to 4 on a bike), or 16/8 when it has none, and 32 for a ledge jump.
A ledge jump is the step an object takes while it reports `jumping`: it goes on to the
landing tile, a tile past the one the game moves it to first. The jump onto the Pokémon the player surfs on,
or off it (`mounting`), looks the same but goes one tile.
Someone `buried` (the Ninja Boys in Route 113's ash) stands sunk behind the crest of their heap, so only the
top of the head shows, and comes out with a jump in place (`Track::sunk`). The heap falls apart as they do and
stays gone while they stand there `unearthed` (`Presentation::scattered`, `WorldProps::update_heaps`).
Whether the player's step is a run comes from the snapshot's `PlayerInfo::running` (the game's
`PLAYER_AVATAR_FLAG_DASH`), not from B being held: the game walks where running isn't
allowed, indoors for one.
Any new view, such as real 3D models, reads the same tracks, so all views always agree.

`WorldView3D` builds a map in two steps. `plan_world` (`world_plan.hpp`, no Godot) works out
everything from the grid and the game's files: the terrain's input and mesh, the ground's
colours and looks per quarter tile, the water's styles and shoreline, every prop and scene
with its transform (`Xform`, as Godot's `Transform3D`), the contact shade and where people
stand higher. What each tile's surface is (level floor, slope, bank, rock in the sea, water)
is the bridge's to decide: `plan_world` collects what the grid, the objects and the heights
say of every tile (`TerrainFacts`) and `emerald::classify_terrain` answers once for all that
follows ([height-solver.md](height-solver.md)). `ground_materials.cpp` encodes the quarter tiles
for the terrain mesh and shaders. Once the mesh is chosen, it prepares the edge textures,
reusing them when both the mesh and the corresponding class grid match.
`WorldTerrain::build` and `WorldProps::build` turn the plan into MultiMeshes, materials and
textures. `make client-test` checks plans on hand-made grids. The
[map profiler](map-performance.md) measures planning on maps loaded from the ROM.

The game changes metatiles while a map is loaded (ash on Route 113, Pacifidlog's bridges,
`setmetatile` in scripts), and each change bumps the grid's version, so the view rebuilds.
It plans from the plan before (`plan_world`'s `previous`): when the terrain's input is the
same, the plan shares the old terrain mesh and the view keeps its node, and the shoreline is
copied when the water around it is the same. Those are most of a rebuild; what remains (props,
boxes, textures) takes about 18 ms on Route 104, against about 450 ms for a whole rebuild.

If the bridge can't go on (a read it can't make, say), its step returns the error
(`FrameResult::error`; nothing in the bridge throws while the game runs) and `GameSession`
stops stepping and keeps the last snapshot; the client then shows the GBA screen as it was
with the error over it, and a `--frames` run quits with status 1. A bad `--intents` command
quits the same way.

On a bike (`PlayerInfo::on_bike`) the 3D player rides the bike model
(`godot/assets/overworld/bike.glb`, `tools/blender/overworld/bike.py`): `CharacterModel`
puts it under the character, sits the character on it in the last frame of the pack's
`SitDown` clip with its hips on the bike's `saddle` mark, and turns the wheels as far as the
player moved. The cranks turn with them, 0.4 times for each turn of the wheels, and `MountRider`
bends the legs and arms so that the feet follow the pedals and the hands hold the handlebar. Getting on or off rebuilds the player's
model, like a change of sprite.

![The player on the bike](godot-bike.png)

Changing maps is drawn the way the GBA shows it:

- Walking across a connection keeps going: the snapshot says how the coordinates moved
  (`Snapshot::map_shift`), `Presentation` moves its tracks by as much, and the step that crossed
  carries on while the world is rebuilt around the player. The 3D camera sees further than
  the GBA's screen, past the 7 tiles of the next map the game's buffer holds, so
  `WorldView3D` draws the bridge's widened grid (`Host::wide_grid`, the connected maps
  read on from the ROM, two maps deep) and seeds its props (tree looks, grass tufts) in world coordinates that carry
  across connections: what was drawn from the last map is drawn the same from this one.
- A warp fades out and in: `Main` mirrors the game's screen fade (`Snapshot::fade`) with an
  overlay over the stage, the views and the minimap. While the new map loads,
  `Presentation` keeps the last tracks (the screen is black), and snaps to the new map's
  people once it runs; the grid arrives in the same frame, so the world is rebuilt behind
  the black and fades in.
- A battle starts in the client's own view: the bridge keeps the field through the
  transition's grey flashes (drawn by the same fade overlay). Then, whatever the main
  effect, `BattleTransitionOverlay` redoes what the game's screen does to the field
  (`Snapshot::field_composite`) over the stage with a shader: each game pixel's piece of the
  stage's picture moved to where the game takes it from (in flat blocks for mosaic),
  brightened or faded as the game does, and the game's own pixels where it covers the field
  (Pokéballs, mugshots, black). The game screen is stretched over the stage. So the 2D or 3D
  view stays until the screen goes dark, and the GBA screen takes over for the battle.
- People the game hides (the player in a doorway) are hidden (`Track::visible`).

To add 3D content, work in `WorldView3D` (`client/src/world_view_3d.cpp`): tiles come from
the `MapGrid` (rebuilt when `Host::grid_version()` changes, i.e. on map load or a runtime
tile change), and people come from the Presentation's tracks (`gfx_id` says which character).
On maps with solved heights the ground, cliffs and mountains are one mesh the bridge's
`build_terrain` makes from them, drawn with `assets/terrain/terrain.gdshader`
([height-solver.md](height-solver.md#exported-heights)); other maps use boxes.

## Dialogue

![The dialogue box and a yes/no menu in 3D](godot-dialogue.png)

While the game shows a message, `DialogueBox` draws it over the stage (2D and 3D) instead
of leaving it to the small GBA screen: `TextInfo::box()`, the page the game is printing,
so the text types out at the game's own speed, pages turn when the game turns them and
scrolled lines move up. It uses Nunito (a rounded sans, `assets/fonts/`, weight 650) at a
size that follows the window (`window_layout.hpp`), with the GBA's light drop shadow. On a
phone the size gives way so that the save window still ends above the dialogue box, whichever
frame the player chose. The box
keeps its size whatever it says; a rare line too wide for it is drawn smaller. When there's more text, the
game's down arrow bobs just after the last character on the page, where the game's text
printer stopped, while it waits for A: red with a dark outline, in the
shape and colours of `graphics/fonts/down_arrow.png`. The last page waits without it, as on
the GBA. A yes/no menu gets its own box above
it with the cursor. The player's buttons answer it as on the GBA; Space sends an `advance_text`
intent and 0-9 `choose`. The yes/no box is a menu, so it has the menu
frame, as on the GBA (see below). Other list menus get one too (see "Other menus" below).

### Calls

![A call on the PokéNav in 3D](godot-call.png)

A call on the PokéNav (Match Call: a trainer phoning in while the player walks) is text of
kind `TextKind::Call` in the snapshot. `DialogueBox` draws it like a message, page by page as the game
prints it, but in the call window's style (`calls` in the style file, `match_call` in Emerald:
the PokéNav window's green frame), with the PokéNav turning at its left as the GBA's icon
does: a model (`tools/blender/overworld/pokenav.py`) in a small view of its own, drawn only
during a call. A advances it, and the last A hangs up.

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
- `dialogue`, `menus` and `calls`: which style each kind of window uses, a style name or
  `"frame"` for the player's choice (a style with an `icon`, a model under `assets/`, draws the phone). In Emerald the dialogue box is always the message box frame
  (`DrawDialogueFrame`) and the choice styles menus and yes/no boxes (`DrawStdWindowFrame`);
  a game whose choice styles its dialogue box says `"dialogue": "frame"`.

Each window the client draws asks for the kind the game gives it (`GameWindow::kind()`): the
dialogue box is `Dialogue`; its yes/no box, the start menu and the save info window are
`Menu`, so in Emerald they follow the FRAME option as on the GBA.
`WindowStyles::style_for(kind, frame)` picks the style; the frame is `Snapshot::window_frame` (read
from the save's options), or `--window-frame N` to force one. `WindowStyle::draw` paints any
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
items the game built (`Snapshot::menu`'s `items`, with the player's name) and its cursor, in the
same frame as the dialogue box. The keyboard drives the game's own menu (Enter opens and
closes it, arrows, Z, X). SAVE stays on the stage: its
question and messages are in `DialogueBox`, with the yes/no menu, and `SaveInfoWindow` draws
the info window (`Snapshot::save_info`) in the top-left corner, all in the same frame. What
the other items open (bag, party, Pokédex…) still shows on the GBA screen. Coming back, the stage goes black
while the field is rebuilt and then fades in with the menu already drawn (the snapshot keeps
the menu through the fade), as on the GBA, rather than flashing the GBA screen and then the
menu.

## Other menus

![The Pokémon Storage System's menu in 3D](godot-pc-menu.png)

`ListMenu` draws every other list menu the game puts over the field while a script runs
(`Snapshot::menu` of any kind but `MenuKind::Start` and `YesNo`): a script's multichoice, such as "Which
PC should be accessed?", and the PC's own menus, such as the Pokémon Storage System's (WITHDRAW,
DEPOSIT, MOVE POKéMON, MOVE ITEMS, SEE YA!), the player's PC and its item storage. It lists the
labels the bridge read with the game's cursor, in the menu frame, and stands where the game put
its window (`MenuInfo::left`/`top`, in GBA tiles), against the nearer edge, so it sits above the
dialogue box as on the GBA. Where the game describes the option under the cursor in the message
box, the description is the snapshot's text, so `DialogueBox` shows it and it changes as the
cursor moves. The player's buttons drive the game's own menu. What an
option opens (the storage boxes, the item list) is a screen of its own and still shows on the
GBA screen.

## Map name pop-up

![The map name pop-up in 3D](godot-map-popup.png)

Entering a map that shows its name (a town, a route; not a house), the game slides the
location's name down into the top-left corner, holds it for two seconds and slides it back up.
`MapNamePopup` draws it over the stage from `Snapshot::map_popup`: the name, how far it is on
screen (`shown`, so it moves with the game's own slide) and its theme. Emerald picks the
pop-up's look by place (wood for towns and routes, marble or brick for cities, stone for
caves, underwater...), so each theme is a window style, `map_popup_<theme>` in
`assets/ui/windows_bpee.json`, taken from the theme's graphics by `tools/gen_window_styles.py`
(the picture's main colour as the page, the outline's rows as bands, white text with the
theme's dark shadow).

## Fly

![Flying off on the bird and flying in at Rustboro](godot-fly.png)

`WorldView3D` draws Fly's bird (`Snapshot::fly`, `godot/assets/overworld/fly_bird.glb` from
`tools/blender/overworld/fly_bird.py`) where the game shows it, so it follows the GBA's own
path and timing: its east-west offset from the player as it is, and going up the GBA screen
as climbing as well as heading north (the top-down screen shows flying away as going up), on
the ground at the player's tile. It faces the way it flies and flaps its wings. While the
player rides it (`rider`), the player is drawn on it instead, seated like on the bike (the
bird is the player's mount, with a `saddle` mark), and faces where it flies.

## Surf

`WorldPeople` draws the Pokémon the player surfs on (`Snapshot::surf_mount`,
`godot/assets/overworld/surf_pokemon.glb` from `tools/blender/overworld/surf_pokemon.py`): the round, dark
blue one the game draws whichever Pokémon knows the move. It waits on its tile while the player jumps
onto its back or off it. Ridden, it is the player's mount, as the bike is: it goes and turns with
them, and `MountRider` rests their hands and feet on its `hand_` and `foot_` marks. A foot goes only as far towards its mark as the
leg is long, so that riders of any build fit. It bobs when the
GBA's does, half as high as the GBA's screen shows (`SurfBob`), and the player with it. It and its rider are mirrored in ponds like
other people.

The jump on and off is a step while the player reports `mounting`: as high and as long as a ledge
jump, but one tile. The player's sprite changes as it starts, so `Presentation` keeps the player's
track through a change of sprite.

## Field move banner

![A field move's banner over the 3D view](godot-field-move-banner.png)

`FieldMoveBanner` shows a field move's banner (`Snapshot::field_move_banner`) over the stage with
the GBA's own pixels: the part of the GBA screen it covers, so the streaks and the Pokémon's
sprite are the game's, at the GBA screen's height (the screen scaled to the stage's height and
centred, so the Pokémon keeps its proportions). A banner that reaches the GBA screen's edge
goes on to the stage's, its edge column stretched (the streaks run sideways).

## Characters

In 3D the player and the people of Littleroot are rigged, animated characters: models from our
own [character generator](character-generator.md) and from Quaternius's
[Ultimate Animated Character Pack](https://quaternius.com/packs/ultimatedanimatedcharacter.html)
(CC0, `assets/quaternius_characters/`). The player is the generated `brendan_normal` for the
boy and `may_normal` for the girl, picked from `gPlayerAvatar.gender` in the save (the
looks file's `player` list).

NPCs get a model by their sprite (`OBJ_EVENT_GFX_*`), so a character looks the same
wherever the game uses that sprite. The table is the game's data,
`godot/assets/characters/looks_bpee.json` (loaded by `CharacterLooks` for the ROM's game
code; see [game-data.md](game-data.md)); each entry names a
model file, colours per material (the pack's skin is near-black in this export, so every
entry sets it), a height in tiles (the player is 1.5, adults ~1.65-1.75, children ~1.1)
and an optional sideways stretch for a heavier build, or a generated model
(`characters/generated/<sprite>`, made by the [character generator](character-generator.md),
which carries its own colours). It covers everyone who appears in Littleroot Town, both houses
and Professor Birch's lab, and a few people in Oldale:

| Sprite | Who | Model |
|---|---|---|
| `RIVAL_BRENDAN_NORMAL`, `BRENDAN_NORMAL` | the rival (or player) Brendan | generated |
| `RIVAL_MAY_NORMAL`, `MAY_NORMAL` | the rival (or player) May | generated |
| `MOM` | the player's mom | generated |
| `WOMAN_4` | the rival's mom | `Casual3_Female` |
| `NORMAN` | Dad | `Suit_Male` |
| `NINJA_BOY` | the rival's sibling | `Ninja_Male` (child height) |
| `PROF_BIRCH` | Professor Birch | generated |
| `SCIENTIST_1` | Birch's aide | `Doctor_Male_Young` |
| `TWIN` | the little girl in town | generated |
| `FAT_MAN` | the man in town | generated |
| `BOY_2` | the boy in town | generated |
| `GIRL_3`, `MART_EMPLOYEE`, `MANIAC` | Oldale's girl, Mart guide and footprint man | generated |

The game draws some things as objects too, because they can go. They have looks marked `still`: a model
from `tools/blender/overworld/`, never animated and left out of the water's reflections. A look that `turns`
faces the way its sprite does, as a person would; the others are never turned.

| Sprite | What | Model |
|---|---|---|
| `CUTTABLE_TREE` | the small tree Cut fells | `overworld/cut_tree` |
| `BREAKABLE_ROCK` | the rock Rock Smash breaks | `overworld/breakable_rock` |
| `ITEM_BALL` | an item to pick up | `overworld/item_ball` |
| `BIRCHS_BAG` | the bag with the first Pokémon | `overworld/birch_bag` |
| `FOSSIL` | the fossil the Mirage Tower leaves behind | `overworld/fossil` |
| `MR_BRINEYS_BOAT` | Mr. Briney's boat, also under way | `overworld/briney_boat` (turns) |

A berry tree is a still thing too, but its sprite's name doesn't say what grows there. Its model comes from what the
bridge reads (`ObjectInfo::plant`): the looks file's `plants` table has a model for each stage, with `{kind}` where
the plant's kind goes (`"overworld/berry_{kind}#berries"`), so when a tree grows, its model is exchanged. The models
are from `tools/blender/overworld/berry_trees.py`.

A look can name a `mount`, a model that this person always rides: the triathletes on Route 110 and
the rival sit on the player's bike. What the player rides comes from the game.

Every person in the game has a look. Other sprites (Pokémon such as the movers' Vigoroth, dolls
and the truck) are still capsules: purple for NPCs, orange for trainers. To give
another sprite a look, add an entry to the table of looks above; the GLBs are binary conversions
of the pack's glTF files, and any other model from the pack can be dropped in the same way.

The animation follows the real movement, not the keyboard. Each object's `Presentation`
track says when a step started and how long it lasts, so `CharacterModel` plays `Walk`
during a 16-frame step, `Run` during an 8-frame step and `Jump` during a ledge hop, with
playback speed matched to the step length. It returns to `Idle` once the character has
stood still for 4 frames, so back-to-back steps don't flicker, and NPCs start their idle
loop at random points so a crowd doesn't breathe in unison. The body turns smoothly
toward the facing direction. The status panel shows the player's animation (`anim Walk`).

Generated characters also change their face, which is a strip of drawn faces in one texture:
`CharacterModel::show` moves the `Face` material along it (`paint_figure.gdshader`'s
`expression`) and hides the eyes' geometry when they are shut (`hidden`). They blink at
random moments, and look surprised while the game shows a "!" over their head. The icon
itself (`ObjectInfo::emote`: "!", "?" or a heart) is drawn by `WorldPeople`, always toward
the camera and in front of everything, and pops up as the game's sprite does
(`Track::emote_rise`).

`--player-model NAME` forces another model from that folder for the player.

## Enhanced scenery

Littleroot’s grass is the default lawn across the world. The `lawn` weight in
`native/data/ground_looks.json` controls how much detail each ground class receives.
The class supplies its colour, so long grass stays darker and Fortree keeps its leaf
litter. Sand at doorsteps, worn paths, ash and thick turf use their own looks.

The client estimates lawn growth when it plans the terrain (`grass_growth.hpp`).
Trees give full height. Sheltered rock faces, fences, hedges, rear gardens and
encounter grass favour taller blades. Cliff tops, beaches, volcanic ground and
ash favour shorter, drier grass. Paths, paving, stairs and building fronts
wear grass down. A flood from streets finds walkable approaches up to ten
steps from doorways. This estimate never changes collision or encounters.

The `grass_growth` section of `native/data/ground_looks.json` supplies effects
for ground classes, object types and terrain features. Ground and object names
match exactly first, then by family (before the first dot). Each effect has a
`radius` in tiles (0 < radius ≤ 10). Optional `growth` and `moisture` values
range from −1 to 1. `wear` removes a fraction of growth (0–1) after other
effects. `path` marks destinations for doorway traffic. The strongest increase
and decrease of each kind count, so a row of fences has the same reach as
one fence. Effects stay on the same level except where a wall exposes the
higher terrace.

One filtered texture holds two stacked RGBA8 images at one pixel per tile.
The upper image stores grass height, moisture, traffic and proximity to water.
The lower image tracks canopy, rock, fresh water and salt water separately.
Both images use the same terrain levels and effect radii. Proximity falls
off linearly with distance from each source.

Enhanced scenery uses these fields to lighten the centres of existing roads,
scatter stones near cliffs and leaves near trees, and darken damp soil.
A thin foam edge follows the beach. Rock faces pick up water stains and
exposed shelves catch more light. Turning the setting off skips those shader effects.

Height drives tuft size, density, colour and surface relief. Moisture makes
fresh banks greener and saltwater banks warmer, independently of height. Water
connected to open sea borders or offshore rocks counts as saltwater. Ponds and
waterfalls stop the search, so enclosed lakes can stay fresh even when the game
uses ocean tiles. The shader adds noise in connected world coordinates, fading
it out at maximum growth.

Open **F1** or tap **DBG** and switch **Enhanced scenery** off to skip the
extra painted blades, moving shade, ground weathering and optional decorative
meshes. The grass texture and colour variation stay on. The choice takes effect
immediately and is saved.

- Run `python3 tools/lawn_texture.py` with NumPy and Pillow to regenerate the lawn
  in the upper left RGB cell of `meadow.png`. Reimport the atlas with mipmaps.
  The terrain, grass-topped ledges and water banks share this texture and use
  connected world coordinates. Coarser levels of the contact mask shade the grass.
- `WorldTerrain::landscape` loads optional scenes from `godot/assets/landscape/`
  by map name, including neighbouring maps so the town stays visible from Route 101.
  These level-ground decorations have no effect on collision or interactions.
- `littleroot.gd` builds the decorations in tile coordinates when the scene first loads.
  `garden.gdshader` reads wind weights and the phase of falling leaves from the UVs.
  Keep both sides of the Route 101 transition and the three thresholds visible when
  reviewing changes.

## Nature props

Trees, flower beds, signs, stairs and buildings are *objects*: `emerald::ObjectMap` (bridge) finds
them by their metatiles, and each one gets the model its type names. Both are data
(`native/data/object_types.json`, `native/data/objects_bpee.json`; see
[objects.md](objects.md)), including location overrides that draw another type at a map
or at one place on it. A type without a model yet is a crossed-out crate the size of its
footprint. Outside the map the game draws the layout's 2x2 border block, which for most
towns is forest, so trees are found there too and the town sits in a forest rather than a void.
Tall grass and ledges come from tile behaviors instead (`features::find`).

The models are our own, of the General tileset's sprites (`assets/overworld/`,
`assets/nature/`, built from code by `tools/blender/`); the small tufts on plain grass are from the
[Kenney Nature Kit](https://kenney.nl/assets/nature-kit) (CC0, `assets/kenney_nature/`):

| Object or feature | Model |
|---|---|
| tree (2x2 tiles) | `nature/tree` or `nature/tree_b` (picked per tree), between its two trunk tiles, at 0.97 ± 0.05 of its modelled size and any turn |
| flower bed | `overworld/flowers`, one clump per tile, any turn |
| tall flowers (Verdanturf, Route 117) | `overworld/tall_flowers_yellow`, `overworld/tall_flowers_pink`, one clump per tile, any turn |
| tree of Fallarbor and Routes 113 and 114 | `overworld/fallarbor_tree`, on its pair of trunk halves, always the same way round |
| tree of Mossdeep and Route 127, big tree, white rock | `overworld/mossdeep_tree`, any turn; `overworld/mossdeep_tree_big`; `overworld/white_rock` |
| Slateport's market | `overworld/market_stall` (`wide`, `narrow`, and `gate` over the ways in), `overworld/market_goods` (a mesh per kind) |
| parasol, sun lounger, air mat | `overworld/parasol` (`blue`, `red`, `green`), `overworld/sun_lounger`, `overworld/air_mat` |
| Abandoned Ship, its ramp | `overworld/abandoned_ship` (`ship`, `ramp`) |
| sailing boat, rowing boat, bollard, round bush | `overworld/sailboat` (`one`, `pair`), `overworld/rowboat`, `overworld/bollard`, `overworld/round_bush` |
| low white wall (Slateport, Routes 110, 122 and 123, Battle Frontier) | `overworld/sea_wall`, a mesh per side or corner of the tile it runs along |
| Dewford's houses and Town Hall | `overworld/dewford_house`, `overworld/dewford_hall` |
| tree of Dewford and Routes 105 to 107 | `overworld/dewford_tree`, one tile wide, any turn |
| Lilycove's houses, museum, Department Store, Contest Hall, motel and harbor | `overworld/lilycove_house`, `_house_wide`, `_museum`, `_store`, `_contest_hall`, `_motel`, `_harbor` |
| steps up to Lilycove's museum, white beacon | `overworld/lilycove_museum_steps` (`upper`, `lower`), `overworld/beacon` |
| Pacifidlog's houses, rafts and the steps down from them | `overworld/pacifidlog_house`, `overworld/raft` (`reeds_<edges>`, `reeds_under_<edges>`, `steps`) |
| Pacifidlog's floating logs | `overworld/floating_logs`: `log`, its `foam`, and `deep`, the streak seen when it is under water ([Floating logs](#floating-logs)) |
| Lavaridge's hot spring and the steps into it, the duckboards and their steps, the sand baths, steam | `overworld/hot_spring`, `overworld/duckboard` (`boards`, `steps`, `steps_wet`, `post`), `overworld/sand_heap`, `overworld/steam` (a mesh per place it comes up from and half of the puffs) |
| the Battle Frontier's facilities | `overworld/battle_tower`, `_dome`, `_factory`, `_pyramid`, `_palace`, `_arena`, `_arena_gate`, `_pike` |
| its houses, lounges, Exchange Service Corner, Ranking Hall and reception gate | `overworld/frontier_house`, `_house_wide`, `_lounge`, `overworld/exchange_corner`, `overworld/ranking_hall`, `overworld/reception_gate` |
| its arches, flags, troughs of flowers, and planters beside a white block | `overworld/frontier_arch`, `overworld/frontier_flag` (a mesh per edge of the wall), `overworld/flower_trough` (a mesh for each of a trough's nine tiles), `overworld/planter_block` (`n`, `s`) |
| the Pokémon League, the gates before it, Ever Grande's stone walls and low flowers | `overworld/pokemon_league`, `overworld/league_gate` (`wide`, `narrow`), `overworld/cobble_wall` (a piece per way it joins), `overworld/low_flowers_pink`, `_yellow` |
| Trainer Hill and its gate, Mirage Tower | `overworld/trainer_hill`, `overworld/trainer_hill_gate`, `overworld/mirage_tower` |
| waterfalls | `overworld/waterfall`: `brink` (`brink_w` and `brink_e` at its ends), `sheet` and `foam`, a tile each ([Water in models](#water-in-models)) |
| Sootopolis's houses and tower houses | `overworld/sootopolis_house`, `overworld/sootopolis_tower`, each also `_shutters` and `_diamond` for those without a door |
| Sootopolis's low walls and steps, the Cave of Origin's gate and its posts | `overworld/sootopolis_wall` (a mesh per tile of wall), `overworld/sootopolis_steps`, `overworld/sootopolis_gate`, `overworld/sootopolis_post` |
| brown rock on beaches and in the desert | `overworld/brown_rock` |
| sprouts, rocks, heaps of ash and crater of Fallarbor and its routes | `overworld/sprout` (a mesh per quarter tile it grows in), `overworld/olive_stone`, `overworld/pale_stone` (broken off the pale cliffs, also on Route 115), `overworld/ash_heap`, `overworld/crater` |
| sign, wooden notice board | `overworld/sign`, `overworld/wood_sign`, facing south |
| Safari Zone's entrance | `overworld/safari_entrance` |
| puddle, bed of soft soil | `overworld/puddle`, `overworld/soil_bed`, a mesh for each of a patch's nine tiles, and for a bed's north and south rows where it lies lower in them and its corners where they fill their tiles |
| tall grass, long grass, ash-covered grass | `overworld/tall_grass` (meshes `long`, and `tuft_0` and `ash_0` to `_3`, picked and turned per tile), one per tile |
| plain grass | occasional `kenney_nature/grass` tufts |
| planter, hedge, fence | `overworld/planter`, `overworld/flower_box` in Verdanturf, `overworld/hedge`, `overworld/fence`, `overworld/iron_fence` in Rustboro, `overworld/blue_fence` around Lilycove, `overworld/log_fence` around Mauville (hedges and fences join their neighbours) |
| lamp post, Gym sign | `overworld/lamppost`, `overworld/gym_sign` |
| stairs, worn steps in brown rock | `overworld/stairs`, `overworld/rock_stairs` |
| sea rock (grey) | `overworld/sea_rock`, at a random size, height and turn, also for the one-tile rocks in shallow water |
| wooden bridge, dock | `overworld/bridge`: a tile of planks across the bridge's run, with side boards, nails and posts where it stops, and ripples where the posts meet the water |
| log bridge | `overworld/log_bridge`: a tile of logs across the bridge's run, at the deck's height; people on the bridge stand on it, others pass under |
| cycling road (Route 110) | `overworld/cycling_road`: a tile of deck with rails where it stops, slanted on its ramps, and pillars |

Each model's mesh (the first mesh in its GLB) goes into a MultiMesh per 8x8 tile chunk of the
map (`ChunkTiles`), so hundreds of trees and flowers are a few draw calls and those out of view
are left out. The terrain's mesh is cut into the same chunks. Rotation, scale and offset come from a
hash of the object's bottom-left tile, so the town looks the same every time.

To try other models, drop GLB files into `assets/` and change the type's model (paths under
`assets/`) in `native/data/object_types.json`.

## Ledges

Ledges (the one-way ridges you can jump down but not climb) come from `native/src/ledges.cpp`,
which `features::find` calls. It goes by the tiles' behaviors: `MB_JUMP_SOUTH` and the other three are the ridge itself, and
`MB_JUMP_SOUTHEAST` and the others are its outside corners (they can't be jumped). An
inside corner, where a ridge turns back around the low ground (Route 101's `0x06E`), is a
plain blocked tile, so it is recognised by the two ridges that run into it, or where one of
them is a cliff (Lilycove City) by its metatile (`ledge_corners` in `tiles_bpee.json`). Each ledge
tile becomes a `FeatureKind::Ledge` with the way it drops (`facing`) and which piece of
the ridge it is (`LedgeShape`: a straight run, its left or right end seen from below, a
ledge one tile long, an outer or an inner corner), read from which neighbours it joins.

`WorldView3D` places one piece of a kit per ledge tile (`assets/overworld/ledges.glb`, one mesh
per shape, batched like the props) and turns it to the drop. The pieces are one
cross-section swept along the ridge line, shaped as the edge of a step down, the way the
GBA draws a ledge: the grass of the high side hangs unevenly over a rock lip, a sloping
face of mauve-brown rocks about half a tile wide, each running from the lip to the foot, drops
half a tile (half a terrain step), and a soft shadow lies on the ground below it. Mostly the solved
heights are the same on both sides, so behind the lip the high ground slopes back down to the ground
over a tile, lit like flat ground so the game's camera can't see it. At the ends of a ledge
the step comes down into the ground. As on the GBA, the ledge runs through the half of the
tile it drops to. Where the solved ground
behind a ledge really is higher (Route 112's terraces, Lilycove), its tile is a step
(`TerrainTile::step`): the terrain draws it at the level it drops to, in that ground's colours, and
ends the high ground at its edge, and a `ledge_step` piece as tall as the drop fills the tile
between them. A ledge is the same rock as the cliffs around it, so it takes the colours of its
tile's terrain style (`WorldPlan::Batch::rock`). Each piece holds whole repeats of the rocks, so the
pieces join without a seam. The shadow is a see-through black, so it darkens whatever
ground it lies on and overlapping shadows at a corner don't fight. A ledge hop peaks at
3/4 of a tile (`HopHeight`, as on the GBA), which clears the lip. The kit is built from
code:

```bash
blender -b --factory-startup -P tools/blender/overworld/ledges.py    # writes assets/overworld/ledges.glb
blender -b --factory-startup -P tools/blender/overworld/ledges_preview.py -- /tmp/ledges --layout route101
make godot GODOT=godot
```

See `tools/blender/overworld/README.md`. Route 101, north of Littleroot, has two ledges:
walk around the lower one and jump down it from above.

## Lighting and shading

`WorldLighting` selects daylight or room light when `WorldView3D` rebuilds a map.
Daylight pairs a warm key with cool sky fill. Rooms have a higher light, warmer
fill and shorter shadows. A room file selects indoor light. Emerald's height
table covers its outdoor maps, so a map absent from that table also gets room
light. Games without a height table default to daylight outside modelled rooms.

- `assets/lighting/sun.gdshaderinc` gives terrain, ledges and painted models the
  same three diffuse tones, with soft transitions and some continuous falloff.
  It leaves a little cool light in shade. Only polished surfaces get glints.
- `paint.gdshaderinc` uses each imported surface's colour, texture, normal map
  and roughness. Tall static meshes darken towards their base. The character
  palette gets the Blender kit's exposure and a soft rim after recolouring.
  Decals, emissive materials and unlit surfaces keep their imported materials.
  Surface overrides and copies of batched meshes keep the GLBs unchanged.
- The [finishes models share](../tools/blender/overworld/README.md#shared-finishes) are the same
  paint with a look on top (`finishes.gdshaderinc`): `paint_wood`, `paint_metal`, `paint_painted_metal`
  and `paint_glass.gdshader`, picked by the material's name, `set_glass` and so on.
- `paint_sway.gdshader` is the same paint for flowers. It leans them in the wind as the
  game's frames do (`sways` in `objects_<game>.json`, [object mapping](objects.md)): by the
  same distance, step by step with a soft ease between, each clump as many steps late as the
  metatile the game draws there. Every clump leans the same way however it is turned.
- `GroundShade` bakes the mapped footprints into a single-channel mask at six
  samples per tile edge on rebuild. It follows the terrain under trunks and
  buildings. The mask and coverage use local map coordinates, while the
  meadow and rock patterns use connected world coordinates.
  Where the ground's look has an edge against its neighbour (`ground_looks.json`'s `edges`:
  sand against anything, the pale paths against grass), the two meet in a crisp, slightly
  ragged line with a darker or lighter rim, in the shape the artwork gives it
  ([ground outlines](height-solver.md#ground-outlines)). `ground_edges.cpp` works out that shape
  as a texture and `ground_edge` in `ground.gdshaderinc` draws it.
  At an edge with lawn on just one side, `grass_fringe` uses the gradient of the four
  nearby samples to turn small tufts around the outline. Their tips overlap loose
  sand and soil more than paving. The overlap moves the class colour, texture and
  normal together, leaving the rim at the roots. Blade detail fades with distance.
  Connected world coordinates keep the fringe in place across map changes.
  An edge against `rock` (grass) or `*` (sand) also follows the foot of a cliff or boulder.
  `TerrainMesh::crisp` carries the floor's share of the colour there. `terrain.gdshader`
  draws the line and turns grass blades along the wall using its surface normal.
- A ground class with `litter` in its look (Fortree's ground) has fallen leaves on it:
  `fallen_leaves` in `ground.gdshaderinc` strews them over three turned grids, fewer where the
  litter ends. Seen from too far away for single leaves they become a tint.
- `stones` in the look (Fallarbor's soil and dug fields) strews small flat stones and clods over it
  in the soil's own colour (`small_stones`), for the dashes the games draw there.
- The `turf` pattern (`grass.turf`, the thick grass of Verdanturf and Route 117) draws short blades
  around the class's colour (`turf`). They are the alpha of the meadow atlas, `meadow.png`, which
  `tools/turf_texture.py` makes from a generated picture. The water's shader draws the ground too and
  a browser may have only 16 texture units, so the blades don't get a texture of their own.
- The *painted* patterns (`ash`, `loose_cobbles`, `trodden_grass`, `ripples`, `dug_soil`, `dirt_path`,
  `bed_soil`) are
  pictures in the lower half of the same atlas, which has eight cells. Each repeats every four tiles and
  keeps only its light and dark around the class's colour (`painted` in `ground.gdshaderinc`). `tools/ground_textures.py` puts a
  generated picture in its cell; its docstring says how to add a ground.
- The beds berries grow in are models (`overworld/soil_bed`), whose material `soft_soil` is drawn by
  `soil.gdshader`: the painted `bed_soil`, crumbly in some places and smooth in others, with the edge cut
  out in the shape of the lawn's blades (`grass_fringe`), so that the lawn under it hangs over the earth.
  `WorldTerrain::grounds` lists the materials of models that are drawn with the ground around them.
- The `cobbles` pattern (Slateport's streets) lays its stones as the artwork does, with a row of upright
  ones along the lawn and a big one in each inside corner. `ground_pieces.cpp` picks each quarter tile's
  piece by the tiles around it, and `tools/cobble_pieces.py` draws the pieces from the game's metatiles into
  one cell of the atlas.
- The sun has one shadow map, fitted to the ground in view (`WorldView3D::shadow_reach`): it
  reaches a little past the top of the view and no further, since everything in its reach is drawn
  a second time for it. In a browser it is 2048 px, else 4096.
- Actors share a soft multiply patch underfoot. It stays on the ground during
  a ledge hop, widens on the bike and hides while flying.

To check a lighting change, capture the same state with `--seed 1` and the
same frame count. Check the cap and house foundations in Littleroot, the tree
line on Route 101 and the white floor motif in Oldale's Pokémon Center. Enter
and leave a room in one session to check that daylight returns.

## Water

Both terrain paths draw the same water batch on cells whose metatile behaviour
is in the game's `surfable` set, and on shallow water the player wades through
(the `shallow` class in the [tile table](game-data.md#tile-table)). The surface
stays at the tile height. The thin sides meet the terrain below it.

On a map rebuild, `client/src/shoreline.hpp` measures distance to the nearest
bank on the widened grid. A gentle bank (a beach, a lawn) is drawn the way the
game's shore metatiles draw it: its land reaches a quarter of a tile into the
water tiles beside it, and the staircase of tile corners becomes a curving
coast. Outer corners are rounded by eroding the land tiles away from the water
before spreading them, inner corners (water with land on two neighbouring
sides) get a fillet, and a channel one tile wide between two beaches keeps most
of its width. The coast of water in a cut bank (`ShoreCell::banked`: ponds, and the sea
where the game draws a brown edge along level land, by `water_ledges` and
`bank_lips` in the tile table) stays on the tiles' edge, because the bank is
drawn over the water from there; only its inner corners get a small fillet. The
bank carries on past rocks and buildings at the shore, whose tiles hide it.
That distance is signed, negative on the land the water tiles
draw. Steep banks (cliffs, rock rising from the water) and other ground the
game draws as water but doesn't surf (ground classes in the water family, such
as puddles) keep their bank at the tile edge. Shallow water is one surface with
the sea beside it and has no bank there. Its land side is a beach like any
other, and its depth never goes past `ShallowDepth`. The sea beside it deepens
away from its softened edge, so the wading water reads as a lighter shelf of
the same sea. Sea rocks contribute line segments where the mesh triangles cross
the solved water plane, including inside cuts. The shoreline stores shallow
depth independently of the rock footprint, so the water around a rock in
the shallows keeps its light colour. Beyond the map, water in
a cut bank has one where the game's border block is land (a pond at the edge of Route 120). The
open sea has no coast there. The RG8 texture samples eight intervals per tile.
Red tracks the signed foam distance, green controls the colour transition.
Beaches fade over three tiles. At steep banks the colour reaches deep blue
within a tile, so rock segments only need to contribute within that radius.

A second texture holds pond, ocean and total water coverage per metatile.
The shader divides the filtered style channels by water coverage to keep
land from diluting a style along the shore. Pond tiles have slow, sparse
ripples and a continuous bank of exposed brown soil (`cut_bank`). The soil darkens
at the waterline. The game also paints the banks' and walls' shadows on the water; ours doesn't, and the
sun's shadows don't fall on it either (`WATER_DRY` in `sun.gdshaderinc`): they end with the land and
the bank. Ocean tiles
have travelling swells and breaking foam. Other surfable behaviours retain
the base water treatment. The sea has the ponds' bank where it lies in a cut bank, which a
third texture marks. Along a wall's foot the bank carries on where the game's water tiles draw a low
ledge (`water_ledges` in the tile table, a fourth texture), except where the wall is to the south.
All of it is one line at the same distance from the shore. The [tile table](game-data.md#tile-table) selects
styles on each tile, including on routes with both kinds of water.

`assets/terrain/water.gdshader` samples that distance in map coordinates for
the turquoise shallows, blue centre and moving shoreline. Ripples and glints
use connected world coordinates so their pattern continues across tiles and
map connections. Where the coast reaches into a water tile the shader draws
the land's ground there, with the terrain's detail and lighting. The water
material gets its own copy of the ground textures in which water quarters
take the colour of the land around them, so the sand or lawn carries on over
the water without a seam. Both the terrain bevel and
curvature shading use the visible water level to keep grassy banks flat. The bed
still sits below the surface. Movement and encounters come from the game.

### Water in models

A model's materials named `water_pool`, `water_flow` and `water_dribble` (Rustboro's fountain) are
drawn with `assets/terrain/pool.gdshader`, `flow.gdshader` and `dribble.gdshader` instead of the paint shader
(`MovingSurfaces` in `world_lighting.cpp`). They keep to the ponds' and sea's look, smooth
colour with a few pale lines and star glints, in the teal the game gives its fountain. The pool's
rings run out from the foam where the streams land; the flow is a few plump streams with white strokes moving along the UVs, whose v is
the time a drop takes to get there, so they speed up as they fall. The
dribble is single drops that creep down the bowl's side and drip off. The pool draws a ring where
each lands, on the same clock (`dribble.gdshaderinc`). `water_puddle` (`puddle.gdshader`) is the still, light
blue water of the puddles, with a pale line along the bank. `water_spring` (`spring.gdshader`) is Lavaridge's hot
spring: the same, with rings where bubbles come up. `steam` (`steam.gdshader`) is the puffs over it, which rise,
spread and break up with the four frames of the tileset's animation. `flag` (`flag.gdshader`) is no water but the
cloth of the Battle Frontier's flags: it waves more towards its loose end, and the shader paints the emblem on it.

`water_fall` (`waterfall.gdshader`) and `water_foam` (`foam.gdshader`) are the waterfalls. They draw by where
the water is in the world, so the bands and the foam run on from one tile's mesh to the next. To the terrain a
waterfall is steps of level water, one per row, and the sheet lies over them as a slope: a surfer on one of
its tiles (`WorldPlan::falls`) is raised by the type's `stand_height`, half a step, which other water
doesn't do. The brink reaches out over the end of the pool above with a thin sheet that fades out there
(`water_fall_pool`, `waterfall_pool.gdshader`), so the pool's colours turn into the fall's. At its two ends the
shaders draw the pool's brown bank on over the edge, where it curves out into the cliff as in the game
(`waterfall.gdshaderinc`; the bank is the water's own, `bank.gdshaderinc`).

### Reflections

Still water mirrors the people around it where the game draws reflections: on tiles whose
behaviour `MetatileBehavior_IsReflective` accepts (bpee.json's `reflective_behaviors`, generated
from the decomp): ponds and Sootopolis's crater lake, not the sea. As on the GBA, only people
(the player, NPCs, the bike they ride) are mirrored, not trees or buildings.
`WorldPlan::reflections` lists the reflecting tiles with their surface height, and the water
styles' alpha marks them for the shader.

While such water is near where the camera looks, `WorldReflection::update` places a
second camera in a `SubViewport` at half the view's size, mirrored in the nearest reflecting
water's level. A camera can't be a reflection, so its X axis is turned back and the water
shader samples the picture at `1 - x`. That camera sees only render layer 2 (`People`, which
every person's meshes are on besides layer 1) and a sun of its own without shadows, so the
pass costs little. Its background is transparent, and the water shows its own colour where
no one is mirrored. Water at another level than the mirror's shows no reflection.

The GBA draws a person's reflection whole on the tile below them, but at the camera's pitch a
true mirror shows only the top of the head of someone standing a tile north of the water. So
people on land stand `ReflectionLift` (1.5) higher in the reflection's pass: the paint shader
(`assets/lighting/paint.gdshaderinc`, and `paint_figure.gdshader` for generated characters) lifts
them by `reflection_lift`, set on their own materials,
when the camera sees layer 20 (`ReflectionPass`, on no node) but not the view's sun (layer 18;
the shadow passes see every layer). Someone on the water (the player surfing) isn't lifted,
so their reflection stays under them; the lift eases as they jump on or off.

In the weather where the game mirrors clouds in such water (Route 120's south, Faraway Island), they
drift over it here too: `WorldReflection::set_clouds` hands `Snapshot::clouds` to the water's shaders
as global shader parameters (`project.godot`), and `mirrored_clouds` (`clouds.gdshaderinc`) draws
them after the game's picture, as rounded puffs. `water.gdshader` shows them on the reflecting tiles,
under the bank and behind the people mirrored, and `puddle.gdshader` in the puddles. They lie
on the map where the game has them, at the same moment, so a pond shows the same cloud in both
pictures.

### Floating logs

Pacifidlog's logs give under the player. The game only swaps their metatiles (afloat, awash, sunk),
so the client moves them itself: `Floats` (`src/floats.*`), part of `Presentation`. Each log is a body
on a damped spring. The player's weight pushes it down and tilts it where they stand, going from
one log to the next as they step, and it bobs back up after. A little swell keeps them all moving. How
a type gives is its `buoyancy` ([objects.md](objects.md#rafts-and-floating-logs)).

`GameSession` places the bodies whenever the grid changes, and they step with the game's frames.
`WorldProps::update_floats` lays the models there, and the player stands on them (`WorldGround::under`). The
camera stays at the logs' resting height, so the picture doesn't bob. The water can't be seen
through, so a log that goes under is cut off by its surface, its foam closes in and a dark streak
comes up (`float_parts`).

The view doesn't build the world again when only such metatiles changed (`same_but_floats`): that
took about 20 ms at every step.

## Weather

`WorldView3D::update_weather` shows `Snapshot::weather`, a little behind the game, whose colours change in steps
(`WeatherEase`). `assets/weather/looks.json` holds how it looks, for any game:

- `light`: what rain's `dark`, a lightning bolt's `flash`, a drought's `glare`, `ash`, `sand`, `fog` and
  `underwater` multiply the sun, the sky's light and the shadows by. `WorldLighting::set_weather` applies them, in
  rooms too. A flash lights the ground up brightly with sharp shadows: it comes quickly and fades slowly, without a
  flicker. No bolt is drawn.
- `rain` and `downpour`: how the drops fall (tiles and seconds), how many are in the air (`amount`, over the GBA
  screen's ground) and how many land (`landings`, a second on each tile) in the heaviest rain.

`WorldWeather` draws the rain. The streaks are one batch that `streaks.gdshader` moves; each has its place in the
world, so the rain doesn't slide along with the camera. Where a drop lands is picked at random on the ground in view:
on water and in puddles it leaves a ring (`rain_ring.gdshader`), which stops at the coast as ripples do; on level
ground only three tiny droplets (`rain_splash.gdshader`), never a ring; on cliffs, ledges and stairs nothing.

In ash and in a sandstorm (`Weather::haze`), as in the game, it is mostly what flies past: `ash`'s flakes sink and sway
(`flakes.gdshader`), and `sand`'s grains, a third of them `other_colour`, are the rain's streaks blown sideways.
Between them turn the original's swirls (`sand_swirls`, `swirls.gdshader`): whirls of grains that widen as they drift.

Dust (`sand_veil`), fog (`fog_veil`) and the haze under water (`water_veil`) are one thin veil over the whole picture
(`veil.gdshader`), thinnest round the player. It is not a sheet in the world, which would cut trees and houses in a
hard line; its banks lie on the ground the camera looks at, so they stay with the map, and a second layer `lift`
tiles higher gives them depth. Fog is much thinner than the game's, and also fills caves and rooms. Under water,
bubbles rise (`bubbles`: the ash's flakes, hollow, falling upwards).

The debug panel's **Weather in 3D** button, or `weather:NAME` in a script (`rain`, `thunderstorm`, `downpour`,
`shade`, `drought`, `ash`, `sandstorm`, `fog`, `underwater`, `game`), shows a weather anywhere, in the
3D view only. It isn't kept for the next start.

## Particles

Where the game draws a burst of ash, water, dust or leaves (`Snapshot::effects`), the 3D view lets particles fly. `Bursts`
(`src/bursts.*`, part of `Presentation`) notes the moment an effect begins and each step of its animation, and keeps it
until the particles are down, which takes longer than the game shows its sprite. One that was there before the view
was (a savestate) is past its start, so nothing flies.

`ParticleLooks` (`src/particle_look.*`, no Godot, `make client-test`) says where each particle is at a moment. That follows
from the burst and its age alone, so particles stop and run with the game's frames. `assets/particles/looks.json` holds
the looks, for any game: a list of sprays for each kind of effect, each with a `shape` (`droplet`, `puff`, `leaf`, `bubble`,
`star`), a `count`, and how they fly in tiles and seconds: from `radius` and `height`, `out` and `up`, with `fall` pulling them
down and `drag` stopping them. `step` is the step of the game's animation they fly at, and `every` repeats it (the
splashing round someone wading). Drops are gone once they are down; the rest come to lie on the ground.

`WorldParticles` draws them all in one MultiMesh of quads that face the camera (`assets/particles/particles.gdshader` draws
the shapes), 512 at most, and nothing at all while nothing flies.

## Footprints, tire tracks and ripples

The marks the game leaves behind people (`Snapshot::marks`: footprints and tire tracks on sand,
ripples on ponds and puddles, for the player and NPCs alike) are drawn where the game puts
them and for as long as it keeps them. `ground_marks.hpp` (no Godot, `make client-test`) says
how each looks at a moment: footprints and tracks stay until the game starts to flicker them
out, then fade instead of flickering; a ripple bubbles in place on the tile of whoever made it,
showing the game's own sequence of pictures, blended into each other, faint and kept inside the
coast, and only on what is drawn as water (`WorldGround::wet`): the game also makes them on soggy grass. `WorldMarks::update` draws them in two MultiMeshes of flat quads, rebuilt every
frame: footprints and tire tracks multiplied into the ground under them
(`assets/terrain/ground_marks.gdshader`, the prints and the straight or turning track drawn by
the shader), and ripples as light rings on the water (`ripples.gdshader`). Both shaders use the stencil
buffer, newest mark first, so marks that overlap in a tile don't darken or brighten each other.

## Buildings

Littleroot's two houses and Professor Birch's lab are models of their own
(`assets/littleroot/littleroot_house.glb`, `assets/littleroot/birch_lab.glb`), and so are
Oldale's and Petalburg's houses, Petalburg's Gym and every town's Pokémon Center and Poké Mart
(`assets/overworld`). Other buildings are crates until they get a model. They are objects (see [objects.md](objects.md)),
found by their whole block of metatiles, copied from the decomp's layouts. Their patterns in
`native/data/objects_bpee.json` are:

- Brendan's 5x5 house, and May's, its mirror image (`mirrored`);
- the lab's 7x5 block;
- the 4x4 Pokémon Center and Mart, whose roof row and bottom corners are optional.

The sign beside each door is an ordinary sign, as in the game, so it gets the sign model
like any other. `WorldView3D` stands the model where its type's `at` says, on the
building's bottom row (the top row is roof the player walks behind, as on the GBA). It
mirrors the model for May's house and draws no boxes on the building's tiles.

The doors that the game animates open and close in step with it (`Snapshot::doors`, through
`Presentation::door_open`). A model's door is a mesh of its own beside the building's,
named for how it moves (`door_swing_right`, `door_slide_right`; see
[the overworld models' README](../tools/blender/overworld/README.md#doors)). `WorldView3D`
finds them as it places a model (`find_doors`), and moves the ones on the tile of a door the
game has open. A building without such a mesh keeps its door shut.

The models are built entirely from code in Blender (4.5 LTS), so they can be changed and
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
`WorldView3D`'s light makes surfaces much brighter than their base colour, so the script
scales the exported colours by `GAME_EXPOSURE` (0.5, in linear space) to make the house
look in the game as it does in the preview, and `preview.py` divides its light by the
same factor. Materials are single-sided: the meshes are closed, and Godot needs that to
light the mirrored house correctly.

## Rooms

Interiors with a room file are drawn as furniture models instead of tile boxes. A room file
is `assets/interior/rooms/<MAP>.json`, named by the bridge's map name (for example
`LITTLEROOT_TOWN_BRENDANS_HOUSE_2F`). It lists the pieces (`assets/interior/<name>.glb`)
with their position in map coordinates (tile (x, y) spans [x, x+1] x [y, y+1], as for the
tiles) and their turn about Y. When the grid is rebuilt, `WorldView3D` looks for the map's
room file. If there is one, it places the pieces, draws no tile boxes and makes the
background black (the dark around a room). The room light complements the floor shading
described below. A piece may have a uniform `scale`.
If the room file has a `floor_shade` (an image and the floor's rectangle), `WorldView3D`
multiplies the floor by it: contact shadows and wear baked in Blender, as the GBA draws
shadows into its floor tiles, since the Compatibility renderer has no ambient occlusion.
The collision, warps and people still come from the game as everywhere else.

A room file with a `light` (Brendan's ground floor, the Pokémon Centers, the Marts and the
shared houses) has all its light baked instead: an image
with the light on every surface, the brightest light it holds (`range`) and the way its sun
shines (`sun`). Each piece lists its meshes' rectangles in that image, looked up with the
meshes' second UVs. `WorldLighting::bake` gives them `assets/lighting/baked.gdshader` (or
`baked_double.gdshader` for leaves and curtains), which
multiplies the paint by that light and undoes the tone mapping, so the room looks as it was
baked. The scene's sun turns to shine the same way and lights the people; on the room it only
draws their shadows. The furniture casts none in the game, so such a room costs less to draw
than one lit live. See "Sunlit rooms" in `tools/blender/interior/README.md`.

The room files are written by the interior tooling, not by hand:

```bash
blender -b --factory-startup -P tools/blender/interior/room.py -- \
    tools/blender/interior/rooms/brendans_house_2f.json /tmp/room --views none --game
```

See `tools/blender/interior/README.md`. The pieces' textures are embedded in the GLBs;
Godot extracts copies next to them on import, which are not committed, and shrinks them to
256 px (`[importer_defaults]` in `godot/project.godot`). An existing checkout keeps the
settings its extracted copies were first imported with: `git clean -fX godot/assets` and
`make godot` re-extract them. The stairs at the
top right of Brendan's house (walk up into them) lead to his room.

## Sound

`GameAudio` (`client/src/game_audio.cpp`) plays the game's sound through an
`AudioStreamGenerator`, on the desktop and the web alike. After each physics tick the session
reads the sound the emulator made (`gh_read_audio`, mGBA's blip buffer) and pushes it to the
player.

The game steps once per physics tick, 60 times a second, but the GBA makes 59.73 frames a
second, so the game runs 0.46% fast, as any emulator synced to a 60 Hz display does. Its sound
is resampled to match: mGBA makes `mix_rate × 59.73 / 60` samples per emulated second
(`gh_set_audio_rate`), so one frame's sound fills one tick, about 8 cents sharp, which nobody
hears. The physics clock still drifts from the sound card's, so every tick nudges that rate by
up to 0.5% to keep the player's buffer half full (dynamic rate control): it neither runs dry
(crackle) nor fills up (lag). When it does run dry (the computer stalled, the game was held),
it is padded back to half full with silence at once. Fast-forward (Tab) is silent, and M or
`--mute` mutes it.

## Running

```bash
sudo apt install libmgba-dev build-essential cmake ninja-build   # plus Godot 4.7.2 from godotengine.org
make rom                                        # build/emerald.gba
make client                                     # godot/bin/libgba3d_client.so
make godot GODOT=godot                          # import the assets, register the extension
godot --path godot -- --rom /path/emerald.gba --save /path/emerald.sav
```

Arguments after `--`:

| Argument | |
|---|---|
| `--rom PATH` | Pokémon Emerald (US); required |
| `--save PATH` | battery save (created if missing) |
| `--state PATH` | savestate loaded at start; F5/F9 or the debug panel save/load it (default: next to the ROM) |
| `--2d` | start in the 2D view instead of the 3D one (the default); F3 toggles |
| `--minimap` | show the 2D view as a minimap over the 3D view (off by default); F2 toggles |
| `--landscape` | put the GBA screen beside the view, with room for the status panel, instead of under it (the portrait layout, the default); F4 toggles |
| `--fullscreen-gameplay` | start in fullscreen gameplay (F11 toggles) |
| `--gameplay` | fill the current window with gameplay, useful for captures at a specific resolution |
| `--touch` | show the on-screen buttons (they come on by themselves on a touch screen, or at the first touch) |
| `--debug` | show every debug overlay: the frame rate, the status panel, NPC id labels and the tile grid (see [Debug mode](#debug-mode)). Off by default, so screenshots and recordings stay clean |
| `--mute` | start with the sound off; M toggles |
| `--camera TURN,TILT` | turn the 3D camera round the player (degrees, clockwise seen from above) and tilt it up or down from the game's angle, as the debug panel's drag does |
| `--zoom F` | 3D camera distance (1 = default framing for the current map, based on 15×10 tiles outdoors; the mouse wheel changes it too) |
| `--window-frame N` | draw windows with frame N (Emerald: 1-20) instead of the one chosen in the game's options |
| `--player-model NAME` | use another character from `assets/quaternius_characters/`, or a generated one (`characters/generated/may_normal`) |
| `--generated-characters` | use the generated model (`assets/characters/generated/`) for every sprite that has one, instead of its look (see `docs/character-generator.md`) |
| `--intents "hold:right,40;hold:up+b,16;face:left;interact:1;text;choose:0;press:l;press:a+r,4;wait:60;view3d"` | scripted input in order: `hold:BUTTONS,FRAMES` holds GBA buttons (a, b, l, r, start, select, up, down, left, right) as raw input; `face:up\|down\|left\|right`, `interact:ID` or `interact:X,Y`, `text`, `choose:N` and `press:BUTTONS[,FRAMES]` are intents; `wait:FRAMES`, `view3d`, `view2d`, `debug-panel` (opens or closes it), `pick:X,Y` (shows tile X,Y in the inspector), `layer:NAME` (the tile colours by the panel's name for them), `state-save:NAME`, `state-load:NAME` and `states` (the debug panel's savestate list) (scripting, tests) |
| `--frames N --screenshot PATH` | quit after N frames, saving a screenshot (the game stops stepping at N) |
| `--seed N` | seed the random numbers (NPCs start their idle animations at a random point), for repeatable screenshots |
| `--render-maps OUT [--maps A,B] [--views game,se,sw,ne,nw] [--scale 24]` | render maps offline for the map viewer instead of playing (`client/src/map_renderer.hpp`; `make maps 3D=1` runs it) |

Controls: arrows move (hold X to run), Z is A, X is B, Enter is Start, Backspace is
Select, A/S are L/R, all passed straight to the game. Space advances text, 0–9 answers a menu, Tab toggles 4× speed
(silent while it lasts), M mutes the sound,
F3 switches 2D/3D, F7 changes the 3D view's sharpness (in a browser on a dense screen), F2 shows or hides the 3D view's minimap, F4 switches between the portrait and landscape layouts, F1 opens
the debug panel, and the mouse wheel zooms the 3D camera. Press **F11** to fill the desktop screen with gameplay
and hide the separate GBA panel. Menus and battles still appear over the game. Press F11 again to
restore the previous layout. On the web the game fills the canvas.

The camera looks down at 52° outdoors. Inside buildings it tilts to 55° and moves 9% closer
relative to the framing for that angle. Camera follow eases over a few frames during movement
and resets immediately on map changes or large jumps.

The logo on the boot splash and the start screen, and the icon of the window, the taskbar and the
browser tab, are `godot/assets/ui/logo/*.png`. `tools/blender/logo/logo.py` makes them all:
change the script and run it again rather than editing the pictures. The splash is imported at full
size, unlike other textures, because the web export takes its loading screen from the import.

### Input

`ButtonInput` (in `GameSession::input`) turns every device into the GBA's ten buttons and
merges them each physics tick into the raw input the game gets: the keyboard (only while
the window has focus), every connected gamepad, the touch buttons and a script's `hold:`.
The bindings are tables in `button_input.cpp`:

| GBA | Keyboard | Gamepad (Godot's SDL names) |
|---|---|---|
| D-pad | arrows | D-pad or left stick |
| A / B | Z / X | bottom / right face button (A / B on an Xbox pad) |
| L / R | A / S | shoulders or triggers |
| Start / Select | Enter / Backspace | Start / Back |

The buttons are the GBA's, so nothing in it is a particular game's.

`TouchControls` draws a D-pad, A, B, L, R, Start and Select, and a 2D/3D button (there is no
F3 on a phone). On a dense screen a second small button, beside it, shows and changes the 3D
view's sharpness (F7; `docs/web.md`, "Phones and tablets"). It shows by itself when Godot finds a touch screen (or at the first touch, or
with `--touch`). It takes several fingers at once (walk and hold B to run); a finger on the
D-pad steers by angle, with the diagonals in the 30° between two directions, and a finger on
a button can slide to another one. With touch on, the layout follows the screen's shape: held
upright, the portrait layout (the view over the GBA screen) with the buttons in a panel
underneath, a third of the height at least; turned sideways, the view alone with the buttons
over it, see-through and kept to the sides (no minimap in the 3D view there: the buttons need
its corner). In battles and menus the GBA screen covers the view as usual.

Headless screenshot. `--fixed-fps 60` gives one physics tick per drawn frame, and with
`--seed` the same run gives the same picture:

```bash
xvfb-run -a godot --fixed-fps 60 --path godot --rendering-driver opengl3 -- \
    --rom build/emerald.gba --state STATE.ss1 --frames 200 --seed 1 \
    --intents "hold:right,40" --screenshot out.png
```

Vertical video. `tools/record.sh [OUT.mp4] [options]` plays in the portrait layout (3D view
over the GBA screen, 3:4) and records it with Godot's Movie Maker at a steady 60 fps, then
converts it to MP4 with ffmpeg (default `recordings/gba3d-DATE.mp4`). Close the window to
stop. The video is 1080x1440 while the window is 540x720: Movie Maker takes its size from the
`.movie` overrides in `project.godot`, not from the window, so any `--write-movie` run records
at that size. Recording renders every frame, so play may run slower than real time; the video
doesn't. The game's sound is in the video too (AAC); Movie Maker mixes it frame by frame,
so it stays in step with the picture. `--mute` records a silent track.

```bash
tools/record.sh clip.mp4 --save emerald.sav --minimap
tools/record.sh clip.mp4 --state STATE.ss1 --frames 600 --intents "hold:right,40"   # scripted, quits at the end
```

## Debug mode

F1, or the DBG button among the touch controls, opens the debug panel (`DebugPanel`,
`client/src/debug_panel.hpp`) in the top right corner. It is ordinary Godot buttons sized for a
finger, so it works the same with a mouse, on a phone and in a browser; while it is open the
touch controls leave the taps on it to the panel. It turns on and off:

- **Frame rate and draw calls** (`DebugStats`): frames per second, the slowest frame of the last
  half second, how many GBA frames per second the game ran (59.7 at full speed, about 240 fast
  forwarded), and the renderer's draw calls and triangles in the last frame.
- **Status panel** (`Hud`): mode, map, player, intents, menus and recent events. Beside the
  GBA screen in the landscape layout, otherwise over the view's top half.
- **Person ids**: each person's local id in both views.
- **Fast forward (4x)**, the same as Tab.
- **Tile grid on the GBA screen** (`GbaTileOverlay`): the metatile grid as the game's camera
  lays it, from where the player is in the frame the picture shows (the camera keeps the
  player's tile at (112, 72), the map drawn 8 pixels up: `field_camera.c`). A camera pan
  (the bike's, a script's) isn't followed.
- **Tap a tile to inspect it** (`TileInspector`): a tap or click on the GBA screen, the 2D view
  or the 3D view (a ray down to the ground) picks a tile, marks it in all three, and lists what
  the bridge knows about it (`emerald::describe_tile`, `native/src/tile_info.hpp`): metatile
  and tileset, behaviour and its tile class, collision and elevation, the data's marks, the
  solved height, surface and terrain style, the ground of each quarter, rocks, a bridge's deck,
  the object it is part of, and the people on it. **Copy** puts it on one line on the
  clipboard; while the inspector is on, taps on the views pick tiles instead of going to the game.
- **Tile colours** (a button that steps through the layers): colours every tile by one of the
  inspector's facts, over the GBA screen and the 2D view and laid on the 3D ground for 16 tiles
  round the player, with a legend of what is on screen: walkable (blocked, surfable), elevation,
  tile class, solved height (its number on each tile of the GBA screen, as is the elevation's),
  cliff role, ground class (per quarter, in the class's own colour) and object type. The facts are
  `describe_tile`'s, kept per grid (`TileFacts`, `client/src/tile_facts.hpp`), which only adds the
  colours.
- **Drag to turn the 3D camera**: a drag on the 3D view (a finger, or the left or middle mouse
  button) turns the camera round the player and tilts it (`DebugOptions::camera_turn`,
  `camera_tilt`), between 10° and 89° above the ground. **Camera back to the game's view** undoes
  it; `--camera TURN,TILT` sets it from the command line, for screenshots from another side.
  The game itself still moves on the GBA's axes: up on the D-pad is north, whichever way the
  camera looks.

Touches that land on the on-screen buttons are the buttons' only, also as the mouse events Godot
makes of them, so a tap on A never picks a tile and a thumb on the D-pad never turns the camera.

and saves or loads the quick savestate (`--state`, or next to the ROM), the same as F5/F9. In a
browser the state is flushed to the page's storage, so it outlives a reload.

**All states** opens the savestate list (`StateList`, `client/src/state_list.hpp`, over
`StateLibrary`, `client/src/state_library.hpp`) in the panel's place. **Save** keeps the game
under the typed name, or the map's ("Littleroot Town", "Littleroot Town 2"...), in a `states`
folder beside the quick state, with a picture of the GBA screen beside it; a typed name that is
already there is replaced. Each row has **Load**, and **Delete**, which asks "Sure?" on the first
tap (no dialog: one would stop the game in a browser). Below them come the real-ROM tests'
checkpoints (`rom_states`, cached in `build/rom-states` beside the ROM), when they were made from
the same ROM; they load like the others and are never changed here. Names keep letters, digits,
spaces, `-` and `_`. While the name field has the keyboard, the keys don't reach the game.
The script commands `state-save:NAME` and `state-load:NAME` do the same (`states` shows the list).

The choices live in `GameSession::debug` (`DebugOptions`), which the views and the HUD read;
nothing in the game changes. They are kept in `user://debug.cfg` for the next start. `--debug`
turns every overlay on, and a scripted run (`--frames`, `--intents`) ignores the saved choices
so its pictures stay clean.

## Status

- Plays on the desktop and in a browser, including the 3D view, a long play and a battery
  save that survives a reload.
- Touch was checked in headless Chromium emulating a Pixel 7; gamepads haven't been tried.
- The bridge under it is tested against the ROM (`make test`). The client's own logic that
  needs no Godot (`Presentation`'s tracks, the 3D view's plans, the keypad icons in text,
  intent descriptions) has tests in `client/tests` (`make client-test`); `Presentation`
  keeps to plain C++ (`TileVec`, not `godot::Vector2`) so they run without Godot. CI's
  `renders` job shows what a PR changes in the 3D view.
- Not done: native battle UI and the screens behind the start menu, models for most
  buildings past Petalburg, and models for most NPCs outside Littleroot (they are capsules).
