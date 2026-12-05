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
Godot client (C#)                         Emerald.Bridge (C#)                       libmgba
 2D view / 3D layer  ── raw keys + intents ──►  Controller -> keys ──────────►  one frame
        ▲                                                                          │
        └──── Presentation ◄── events ◄── Snapshot ◄── memory (pokeemerald symbols) ┘
```

- Design of the bridge (contract, modes, intents, map grid):
  [docs/emerald-bridge.md](docs/emerald-bridge.md)
- The Godot client (views, running, extending the 3D layer):
  [docs/godot-client.md](docs/godot-client.md)

## Quick start

Requirements: `libmgba-dev` (mGBA 0.10+), .NET 8 SDK, and Godot 4.7.2 (.NET build).

```bash
sudo apt install libmgba-dev dotnet-sdk-8.0
make host                                    # host/libgbahost.so
make godot GODOT=godot                       # import assets + build the C# (once, and after pulling)
make test                                    # C# bridge tests
godot --path godot                           # the demo (a built-in fake game, no ROM)
godot --path godot -- --rom emerald.gba --save emerald.sav --3d
```

Use your Godot command for `GODOT=` (e.g. `godot-4`). Without the `make godot` step,
running from the terminal fails with "Cannot instantiate C# script ... Main.cs", because
Godot only builds C# and imports models from the editor or when asked to. Tested with
Godot 4.7.2.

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

The ROM isn't included. Without one, everything runs against `FakeEmerald`, which lays
out memory exactly like the real game and simulates enough of the overworld to test the
bridge.

## Layout

```
host/                   libgbahost.so: flat C API over libmgba (stepping, memory, savestates)
bridge/                 Emerald.Bridge: snapshot reader, map grid and heights, controller, events, host, fake game
  data/bpee.json        symbols and constants from the decomp (tools/gen_emerald_data.py)
bridge.tests/           xUnit tests (fake game, plus libmgba on the test ROM)
godot/                  Godot 4.7.2 C# client: 2D view, optional 3D layer, GBA-screen fallback
tools/gen_emerald_data.py   regenerates bridge/data/bpee.json from the pokeemerald decomp
tools/gen_window_styles.py  regenerates the client's window styles from the decomp's frame graphics
tools/gen_tile_shapes.py    regenerates bridge/data/shapes_bpee.json (which tiles are cliffs) from the decomp's tilesets
  tile_shapes/bpee.json     its hand-checked labels
tools/mapcheck/             checks the ground heights on every outdoor map (results_bpee.txt is committed)
tools/map_report.py         draws where those checks fail, on the GBA's tiles, as one HTML page
tools/blender/          builds (and previews) the Littleroot house model in Blender
  interior/             interior furniture and rooms: shared tooling, one script per piece, room files
  nature/               outdoor models built from code (the tree in two looks, plus check_tree.py that measures it), with the interior tooling's helpers
  overworld/            outdoor models: trees, flower beds, signs, Professor Birch's lab
.claude/skills/model-location/   the reusable workflow for modelling a location from a screenshot
docs/                   design notes and screenshots
```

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
`python3 tools/gen_window_styles.py pokeemerald` (needs Pillow). Which tiles draw cliffs
(`bridge/data/shapes_bpee.json`) comes from its tilesets and the labels in
`tools/tile_shapes/bpee.json`: `python3 tools/gen_tile_shapes.py pokeemerald` (needs Pillow).

## Credits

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
