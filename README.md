# gba3d

A client that plays Pokémon Emerald (US) through its own view (a simple 2D view now,
3D on top) while the real game runs underneath. The client embeds mGBA and steps it one
frame at a time. Each frame it reads a **snapshot** of what is true in the game (map,
player, NPCs, control mode, dialogue, menus). You move the player directly with the
keyboard, as on a GBA; for actions around that the client sends **intents** ("talk to
the NPC next to me", "pick option 1"), which a controller next to the emulator turns
into button presses. Battles and menus fall back to showing the GBA screen.

![3D layer with the 2D view as a minimap](docs/godot-3d.png)

```
Godot client (C++)                   the bridge (C++)                              libmgba
 2D view / 3D layer  ── raw keys + intents ──►  Controller -> keys ──────────►  one frame
        ▲                                                                          │
        └──── Presentation ◄── events ◄── Snapshot ◄── memory (pokeemerald symbols) ┘
```

The bridge is C++20 (`native/`). The Godot client is C++ too, a GDExtension (`client/`) that
links the bridge and the emulator host in directly. The bridge also builds into a library
behind a C API (`libgba3d.so`) for `Emerald.Bridge`, a thin C# wrapper that the bridge tests
and the old C# client (`godot/MainCs.tscn`) still use until they move to C++ too.

- Design of the bridge (contract, modes, intents, map grid):
  [docs/emerald-bridge.md](docs/emerald-bridge.md)
- The Godot client (views, running, extending the 3D layer):
  [docs/godot-client.md](docs/godot-client.md)

## Quick start

Requirements: `libmgba-dev` (mGBA 0.10+), a C++20 compiler, CMake and Ninja, Godot 4.7.2, and the
.NET 8 SDK for the tests. Building the ROM from the decomp also needs git, a C compiler,
`libpng-dev` and `binutils-arm-none-eabi`.

```bash
sudo apt install libmgba-dev dotnet-sdk-8.0 build-essential cmake ninja-build libpng-dev binutils-arm-none-eabi
make rom                                     # build/emerald.gba, built from the pret decomp
make client                                  # godot/bin: the client (the first build fetches godot-cpp)
make godot GODOT=godot                       # import assets (once, and after pulling)
godot --path godot -- --rom build/emerald.gba --save emerald.sav --3d
make native test                             # the bridge tests (C#), on the fake game and the real ROM
```

`make rom` (`tools/build_rom.sh`) clones the [pret decomp](https://github.com/pret/pokeemerald)
and its compiler at pinned commits into `build/rom-src`, builds the game and checks it matches
the retail Pokémon Emerald (US) ROM's SHA-1. The ROM is never committed (`build/` is ignored).
The real-ROM tests (`bridge.tests/RomTests.cs`) use it, and fail without it; their first run plays a new game from
boot to cache the states they start from in `build/rom-states`, which takes about a minute.

Use your Godot command for `GODOT=` (e.g. `godot-4`). Without the `make godot` step,
running from the terminal fails ("Cannot get class 'Gba3dMain'"), because Godot only
registers the extension and imports models from the editor or when asked to. Tested with
Godot 4.7.2. The old C# client still runs, with Godot's .NET build after `make native` and
`dotnet build godot`: `godot --path godot res://MainCs.tscn` is its no-ROM demo.

Arrows move (hold X to run), Z is A, X is B, Enter is Start: all passed straight to the
game. Right-click an NPC next to you to talk, Space advances text and 0–9 answers a menu.
F3 switches between 2D and 3D (mouse wheel zooms), F5/F9 save/load a state, and Tab
toggles 4× speed.

Using the bridge directly:

```csharp
using Emerald.Bridge;

using var host = EmeraldHost.Open("emerald.gba");
for (int i = 0; i < 32; i++)
    host.Step(Keys.Right);                       // each Step is one GBA frame; holding Right walks
var talk = host.RunIntent(Intent.Interact(3));   // NPC 3 must be next to the player: turn, press A
var s = host.Snapshot;                           // s.Player, s.Objects, s.Text, s.Menu, s.Mode ...
```

The ROM isn't included: build it with `make rom`, or bring your own. Without one, everything
(still on `libgba3d.so`) runs against `FakeEmerald`, which lays out memory exactly like the real game and simulates
enough of the overworld to test the bridge. The fake is on its way out: new bridge tests run
on the real ROM.

## Layout

```
host/                   gbahost.c: flat C API over libmgba (stepping, memory, savestates)
native/                 the bridge in C++20; with the host also built into libgba3d.so (make native)
  src/                  memory, game data, text, map grid, ledges, map features, GBA video,
                        snapshot reader, controller, events, host loop
  capi/gba3d.h          its C API (opaque handles; snapshots and events cross as JSON)
  third_party/          nlohmann/json
client/                 the Godot client in C++ (a GDExtension, make client): views, windows, 3D layer
bridge/                 Emerald.Bridge: the C# wrapper over libgba3d, and FakeEmerald
  data/bpee.json        symbols and constants from the decomp (tools/gen_emerald_data.py)
bridge.tests/           xUnit tests: the fake game, libmgba on a test ROM, and the real ROM (RomTests,
                        from states RomStates reaches by playing a new game with RomPlay)
godot/                  the Godot 4.7.2 project: scenes, assets, and the old C# client (src/, MainCs.tscn)
tools/mapviewer/        static HTML map viewer generator, Python (layers: graphics, walkable, elevation, behaviours, metatile ids, coordinates, grid)
tools/build_rom.sh      builds Pokémon Emerald (US) from the pokeemerald decomp (make rom)
tools/gen_emerald_data.py   regenerates bridge/data/bpee.json from the pokeemerald decomp
tools/gen_window_styles.py  regenerates the client's window styles from the decomp's frame graphics
tools/extract_sprites.py    overworld sprite sheets of a map's characters from the decomp (build/sprites)
tools/comfy_batch.py        sprites -> 3D models through a running ComfyUI and its "pixel art to 3d" workflow (build/comfy)
tools/comfy_post.py         texture clean-up for those models in headless Blender (run by comfy_batch.py --post)
tools/blender/          builds (and previews) the Littleroot house model in Blender
  interior/             interior furniture and rooms: shared tooling, one script per piece, room files
  nature/               outdoor models built from code (the tree in two looks, plus check_tree.py that measures it), with the interior tooling's helpers
  overworld/            outdoor models: trees, flower beds, signs, Professor Birch's lab, ledges
.claude/skills/model-location/   the reusable workflow for modelling a location from a screenshot
docs/                   design notes and screenshots
```

## Map viewer

Reads maps straight from the ROM (no emulator) and writes a static site you can open from
disk or serve anywhere, so coding agents can generate pages and take screenshots of them:

```bash
make maps ROM=emerald.gba                       # -> build/maps/index.html (all maps)
make maps ROM=emerald.gba MAPS=LITTLEROOT_TOWN,0.1
make maps                                       # demo from a tiny built-in fake ROM
```

Each map page draws the real graphics plus toggleable layers: walkable (incl. surfable,
ledges), elevation, behaviours, metatile id, coordinates and grid; pan, zoom, hover for tile
details, and a map switcher. A Metatiles mode shows every metatile of the map's tilesets
(id, behaviour, layer type, how often the map uses it; unused ones are dimmed), and clicking one
highlights where the map uses it. You can filter to the metatiles the map uses and sort by id, uses or
behaviour (`?mode=metatiles&used=1&sort=uses&select=1A`). Layers and zoom can be set in the URL for screenshots:
`maps/0_0.html?layers=tiles,walk,coord&zoom=32` (file name is `GROUP_NUM`). Output is derived
from the ROM, so `build/` is git-ignored. Pure Python standard library; its tests:
`python3 -m unittest discover -s tools/mapviewer` (`EMERALD_ROM=` adds a real-ROM check).

## Regenerating the Emerald data

`bridge/data/bpee.json` holds only addresses, enum values, map and object names, and the
text encoding. It comes from the [pret/pokeemerald](https://github.com/pret/pokeemerald)
decomp and the `pokeemerald.sym` pret publishes on that repository's `symbols` branch:

```bash
git clone --depth 1 https://github.com/pret/pokeemerald
git -C pokeemerald fetch --depth 1 origin symbols && git -C pokeemerald show FETCH_HEAD:pokeemerald.sym > pokeemerald.sym
python3 tools/gen_emerald_data.py pokeemerald pokeemerald.sym
```

The client's window styles (`godot/assets/ui/windows_bpee.json`: the colours of the
dialogue box and the 20 selectable frames) come from the same checkout's frame graphics:
`python3 tools/gen_window_styles.py pokeemerald` (needs Pillow).

## Credits

- JSON for the native bridge: [nlohmann/json](https://github.com/nlohmann/json) 3.11.3 by
  Niels Lohmann, MIT (`native/third_party/nlohmann/json.hpp`).

- 3D grass models (tall grass, bushes, tufts): the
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
  `tools/blender/overworld/ledges.py` (`godot/assets/overworld/`); the rock texture
  (`tools/blender/interior/textures/rock_cliff.jpg`) was generated with OpenAI's image API
  like the furniture's.
