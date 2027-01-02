# gba3d

A client that plays Pokémon Emerald (US) through its own view (3D by default, with a simple
2D view too) while the real game runs underneath. The client embeds mGBA and steps it one
frame at a time. Each frame it reads a **snapshot** of what is true in the game (map,
player, NPCs, control mode, dialogue, menus). You move the player directly with the
keyboard, as on a GBA; for actions around that the client sends **intents** ("talk to
the NPC next to me", "pick option 1"), which a controller next to the emulator turns
into button presses. The client draws the dialogue box and the common menus itself; battles
and the game's other screens (bag, party, Pokédex…) fall back to showing the GBA screen.

![3D layer with the 2D view as a minimap](docs/godot-3d.png)

```
Godot client (C++)                   the bridge (C++)                              libmgba
 2D view / 3D layer  ── raw keys + intents ──►  Controller -> keys ──────────►  one frame
        ▲                                                                          │
        └──── Presentation ◄── events ◄── Snapshot ◄── memory (pokeemerald symbols) ┘
```

The bridge is C++20 (`native/`), and so is the Godot client, a GDExtension (`client/`) that
links the bridge and the emulator host in directly. It runs on Godot's standard build; there
is no C# left.

- Design of the bridge (contract, modes, intents, map grid):
  [docs/emerald-bridge.md](docs/emerald-bridge.md); how it reads Emerald's memory, and what
  has been checked on the real game: [docs/emerald-reader.md](docs/emerald-reader.md)
- The Godot client (views, running, extending the 3D layer):
  [docs/godot-client.md](docs/godot-client.md)
- Running in a browser (the web export, `make web`): [docs/web.md](docs/web.md)
- Setting up a cloud or CI container with every tool (`tools/setup_cloud.sh`): [docs/cloud.md](docs/cloud.md)
- Comparing every model with the original sprites, and commenting on them (`make viewer`):
  [docs/model-viewer.md](docs/model-viewer.md)
- Continuous integration, the web build on GitHub Pages and desktop releases (`make desktop`): [docs/ci.md](docs/ci.md)

## Quick start

Requirements: `libmgba-dev` (mGBA 0.10+), a C++20 compiler, CMake 3.24+ and Ninja, and
Godot 4.7.2 (the standard build). Building the ROM from the decomp also needs git, a C
compiler, `libpng-dev` and `binutils-arm-none-eabi`.

```bash
sudo apt install libmgba-dev build-essential cmake ninja-build ccache libpng-dev binutils-arm-none-eabi
make rom                                     # build/emerald.gba, built from the pret decomp
make client                                  # godot/bin: the client (the first build fetches godot-cpp)
make godot GODOT=godot                       # import assets (once, and after pulling)
godot --path godot -- --rom build/emerald.gba --save emerald.sav
make test                                    # the bridge tests (doctest), most of them on the real ROM
make client-test                             # the client's tests that need no Godot (Presentation, text icons)
```

`make rom` (`tools/build_rom.sh`) clones the [pret decomp](https://github.com/pret/pokeemerald)
and its compiler at pinned commits into `build/rom-src`, builds the game and checks it matches
the retail Pokémon Emerald (US) ROM's SHA-1. The ROM is never committed (`build/` is ignored).
The real-ROM tests (`native/tests/rom_tests.cpp`) use it, and fail without it; their first run plays a new game
from boot to cache the states they start from in `build/rom-states`, which takes about half a
minute. The tests run in several processes at once (`tools/run_tests.py`; `JOBS=1` for one). `make test TEST_ARGS=-ts=core,video,data` runs only the tests that need no ROM.
Tests of late-game things (PokéNav calls, Fly) start from a finished game's battery save,
`native/tests/saves/emerald_finished.sav`.

Use your Godot command for `GODOT=` (e.g. `godot-4`). Without the `make godot` step,
running from the terminal fails ("Cannot get class 'Gba3dMain'"), because Godot only
registers the extension and imports models from the editor or when asked to. Tested with
Godot 4.7.2.

Arrows move (hold X to run), Z is A, X is B, Enter is Start: all passed straight to the
game. A gamepad works too, and on a phone or tablet (the browser build, `docs/web.md`) the
buttons are on screen. Space advances text and 0–9 answers a menu.
It starts in 3D (`--2d` for the 2D view), in the portrait layout with the GBA screen under
the view (`--landscape` puts it beside), without the minimap (`--minimap`). F3 switches
between 2D and 3D (mouse wheel zooms), F4 between portrait and landscape, F5/F9 save/load a state, Tab
toggles 4× speed (muted while it lasts), M (or `--mute`) mutes the sound, and F1 (the DBG button on a touch screen)
opens the debug panel: the frame rate, the status panel, NPC ids, fast forward and savestates
(`--debug` turns all its overlays on).

To record a vertical video (3D view over the GBA screen, 1080x1440 MP4, needs ffmpeg):
`tools/record.sh clip.mp4 --save emerald.sav`, then play and close the window to stop.
See `docs/godot-client.md`.

Using the bridge directly (C++, linking the `bridge` library from `native/CMakeLists.txt`):

```cpp
gh* emu = gh_open("emerald.gba", nullptr);               // host/gbahost.h
emerald::MgbaCore core(emu);
auto data = emerald::Data::parse(emerald::bpee_json);    // game_data.hpp
emerald::Host host(core, data);
for (int i = 0; i < 32; i++)
    host.step(emerald::keys::Right);                     // each step is one GBA frame; holding Right walks
auto talk = host.submit(emerald::Intent::interact(3));   // NPC 3 must be next to the player: turn, press A
while (!talk->finished()) host.step();
auto& s = *host.snapshot();                              // s.player, s.objects, s.text, s.menu, s.mode ...
```

The ROM isn't included: build it with `make rom`, or bring your own.

## Layout

```
host/                   gbahost.c: flat C API over libmgba (stepping, memory, savestates)
native/                 the bridge in C++20, built with the host into a static library (CMakeLists.txt)
  src/                  memory, game data, text, map grid, ledges, map features, GBA video,
                        snapshot reader, controller, events, host loop
  data/bpee.json        symbols and constants from the decomp (tools/gen_emerald_data.py), compiled in
  data/tiles_bpee.json  what Emerald's tiles mean: behaviour classes, grass tufts (by hand, docs/game-data.md)
  data/heights_bpee.json  every outdoor tile's solved height, terrain style and ground colour
                        (tools/heights/export.py), compiled in; terrain.cpp makes the 3D ground from it
  tests/                doctest tests (make test): libmgba on test ROMs, the GBA screen model, the data,
                        and the real ROM (rom_tests.cpp, from states rom_states reaches by playing
                        a new game with RomPlay)
  tools/                gba3d-data (make data-tool): the bridge's map reading for the Python tools
  third_party/          nlohmann/json, doctest
client/                 the Godot client in C++ (a GDExtension, make client): views, windows, 3D layer
  tests/                doctest tests of the parts with no Godot (make client-test)
godot/                  the Godot 4.7.2 project: scenes, assets, the extension's manifest
tools/mapviewer/        static HTML map viewer generator, Python (layers: graphics, walkable, elevation, behaviours, metatile ids, coordinates, grid, height roles, solved heights; a tile types pane)
tools/modelviewer/      web page of every model beside the original sprites (docs/model-viewer.md)
tools/heights/          height solver: tile heights from metatile roles; export.py writes native/data/heights_bpee.json (docs/height-solver.md)
tools/build_rom.sh      builds Pokémon Emerald (US) from the pokeemerald decomp (make rom)
tools/gen_emerald_data.py   regenerates native/data/bpee.json from the pokeemerald decomp
tools/gen_window_styles.py  regenerates the client's window styles from the decomp's frame graphics
tools/lint.sh, check_rules.py   make lint: formatting, clang-tidy, ruff and the AGENTS.md rules
tools/render_diff.py        before/after pictures of the 3D maps for a PR (CI's renders job)
tools/record.sh             records a vertical video of the game (docs/godot-client.md)
tools/setup_cloud.sh        installs every tool in a fresh container (docs/cloud.md)
tools/blender/          models built from code in Blender (Littleroot's house; preview.py renders one);
                        check_blender_exports.py (CI) checks the committed models match their scripts
  characters/           the parametric character generator (docs/character-generator.md)
  interior/             interior furniture and rooms: shared tooling, one script per piece, room files
  nature/               outdoor models built from code (the tree in two looks, plus check_tree.py that measures it), with the interior tooling's helpers
  overworld/            outdoor models: trees, flower beds, signs, Professor Birch's lab, ledges
.claude/skills/      reusable workflows: model-location (a room from a screenshot), model-building
                        (an outdoor building)
docs/                   design notes and screenshots
```

## Map viewer

Reads maps straight from the ROM (no emulator) and writes a static site you can open from
disk or serve anywhere, so coding agents can generate pages and take screenshots of them:

```bash
make maps ROM=emerald.gba                       # -> build/maps/index.html (all maps)
make maps ROM=emerald.gba MAPS=LITTLEROOT_TOWN,0.1
make maps ROM=emerald.gba OUTDOOR=1              # only outdoor maps (towns, cities, routes, sea, underwater)
make maps ROM=build/emerald.gba MAPS=ROUTE112 3D=1   # also render them in 3D (needs make client, make godot)
make maps                                       # demo from a tiny built-in fake ROM
```

The published one, beside the model viewer, shows the same pages next to the 3D renders without holding
anything of the ROM ([docs/model-viewer.md](docs/model-viewer.md#the-map-tool)).

Each map page draws the real graphics plus toggleable layers: walkable (incl. surfable,
ledges), elevation, behaviours, metatile id, coordinates and grid; pan, zoom, hover for tile
details, and a map switcher. A Metatiles mode shows every metatile of the map's tilesets
(id, behaviour, layer type, how often the map uses it; unused ones are dimmed), and clicking one
highlights where the map uses it. You can filter to the metatiles the map uses and sort by id, uses or
behaviour (`?mode=metatiles&used=1&sort=uses&select=1A`). The sidebar's metatile search takes ids (`270`, `0x071-07D`) and optionally a tileset name (`fallarbor 270`), highlights them on the map, sheet and tile types list, and lists every other map that uses them, with links (`?find=fallarbor+270`). Ids below 0x200 belong to a map's primary tileset, the rest to its secondary one. A sidebar toggle (`ctx=1`) shows, while you hover a metatile there or in the Tile types mode, one place the map uses it with the 24 tiles around it. Layers and zoom can be set in the URL for screenshots:
`maps/0_0.html?layers=tiles,walk,coord&zoom=32` (file name is `GROUP_NUM`). Output is derived
from the ROM, so `build/` is git-ignored.

**3D.** With `--3d` (`3D=1`) the maps are first drawn by the client's own 3D view, the
same ground, terrain, cliffs and props you see in the game, and a 3D mode on each page
(`?mode=3d&view=sw`) shows them from the south at the game camera's own angle (in the proportions
you see in play, at twice the GBA's size across) and in a 2:1 dimetric projection
from each of four sides, with
pan, zoom, and the tile under the cursor outlined and described. Nothing runs live: Godot
renders the images once (`godot --path godot -- --render-maps OUT --rom ROM [--maps A,B]`,
`client/src/map_renderer.hpp`), from each map's grid as the game lays it out when it loads
the map (`GridReader::load`, straight from the ROM's map data). People and what map scripts
change after loading aren't drawn. Rendering needs a display; without one it runs under
`xvfb-run`. Maps are rendered several at a time (one Godot per CPU, `--jobs`/`JOBS=`), and
a map whose renders are newer than the ROM, the client library and Godot's assets isn't
rendered again (`--rerender`/`RERENDER=1` forces it).

It also runs the height solver (`tools/heights`, [docs/height-solver.md](docs/height-solver.md))
on every map: a Tile types mode (`?mode=types`) lists each metatile on the map by the height
role it got and where that role came from, the Height role layer colours the map by role, and
the Height layer shows the solved heights and every constraint the solver had to bend.
Roles can be picked in the Tile types mode, or category by category and then direction by
direction in the Classify mode (a map's metatiles, or a whole tileset), and downloaded as an updated role table. The
heights need scipy (`pip install scipy`); without it the roles still show. `--no-heights`
skips the solver, `--roles` picks another role table. The viewer is Python standard library
plus the bridge's own map reading, `gba3d-data` (`make data-tool`, which `make maps` builds);
its tests run with `make tools-test` (`EMERALD_ROM=` adds a real-ROM check).

## Regenerating the Emerald data

`native/data/bpee.json` holds addresses, enum values, map and object names, the text
encoding and the struct field offsets the reader uses. It comes from the [pret/pokeemerald](https://github.com/pret/pokeemerald)
decomp and the `pokeemerald.sym` pret publishes on that repository's `symbols` branch:

```bash
git clone --depth 1 https://github.com/pret/pokeemerald
git -C pokeemerald fetch --depth 1 origin symbols && git -C pokeemerald show FETCH_HEAD:pokeemerald.sym > pokeemerald.sym
python3 tools/gen_emerald_data.py pokeemerald pokeemerald.sym
```

The tile heights (`native/data/heights_bpee.json`) come from the same checkout and
`tools/heights/roles_bpee.json`, `styles_bpee.json` and `grounds_bpee.json`: `python3 tools/heights/export.py pokeemerald` (needs
scipy; see [docs/height-solver.md](docs/height-solver.md)). What stands on the maps (trees,
signs, buildings) and the model for each is hand-edited data, `native/data/object_types.json` and
`native/data/objects_bpee.json` ([docs/objects.md](docs/objects.md)), and so is what the
tiles mean (doors, ledges, tall grass), `native/data/tiles_bpee.json`. Which file holds
which game information: [docs/game-data.md](docs/game-data.md).

The client's window styles (`godot/assets/ui/windows_bpee.json`: the colours of the
dialogue box and the 20 selectable frames) come from the same checkout's frame graphics:
`python3 tools/gen_window_styles.py pokeemerald` (needs Pillow).

`make check-data` regenerates all three from the decomp `make rom` checked out and fails if
any differs from the committed file; CI runs it.

## Credits

- JSON for the native bridge: [nlohmann/json](https://github.com/nlohmann/json) 3.11.3 by
  Niels Lohmann, MIT (`native/third_party/nlohmann/json.hpp`).
- The bridge's tests: [doctest](https://github.com/doctest/doctest) 2.4.11 by Viktor
  Kirilov, MIT (`native/third_party/doctest/`).
- The client's bindings: [godot-cpp](https://github.com/godotengine/godot-cpp), MIT, fetched
  at build time.
- The model viewer: [three.js](https://github.com/mrdoob/three.js) and
  [gltfpack](https://github.com/zeux/meshoptimizer), MIT, fetched by npm.

- The small tufts on plain grass: the
  [Kenney Nature Kit](https://kenney.nl/assets/nature-kit) by Kenney, CC0
  (`godot/assets/kenney_nature/License.txt`).
- Animated characters (the player and NPCs): the
  [Ultimate Animated Character Pack](https://quaternius.com/packs/ultimatedanimatedcharacter.html)
  by Quaternius, CC0 (`godot/assets/quaternius_characters/License.txt`).
- Dialogue font: [Nunito](https://github.com/googlefonts/nunito) by Vernon Adams and the
  Nunito Project Authors, SIL Open Font License 1.1 (`godot/assets/fonts/OFL.txt`).
- Littleroot's house: modelled for this project after the GBA original,
  built from code by `tools/blender/littleroot_house.py` (`godot/assets/littleroot/`).
- Tree: modelled for this project after a reference image, built from code by
  `tools/blender/nature/tree.py` (`godot/assets/nature/`); its textures are procedural.
- Professor Birch's lab, trees, flower beds and signs: modelled for this project after the
  GBA originals, built from code in `tools/blender/overworld/` (`godot/assets/littleroot/`,
  `godot/assets/overworld/`).
- Interior furniture (Brendan's and May's houses, Professor Birch's lab): modelled for this
  project after the GBA original, built from code in `tools/blender/interior/pieces/`
  (`godot/assets/interior/`); the textures in `tools/blender/interior/textures/` were
  generated with OpenAI's image API (the prompt for each beside it), the rest are drawn by
  the scripts.
- Ledges: modelled for this project after the GBA original, built from code by
  `tools/blender/overworld/ledges.py` (`godot/assets/overworld/`), which also paints the
  rock texture.
- Bike: modelled for this project, built from code by `tools/blender/overworld/bike.py`
  (`godot/assets/overworld/`).
- Fly bird: modelled for this project after the GBA's bird, built from code by
  `tools/blender/overworld/fly_bird.py` (`godot/assets/overworld/`).
- Surfing Pokémon: modelled for this project after the GBA's, built from code by
  `tools/blender/overworld/surf_pokemon.py` (`godot/assets/overworld/`).
