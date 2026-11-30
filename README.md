# gba3d

A client that plays Pokémon Emerald (US) through its own view (a simple 2D view now,
3D on top) while the real game runs underneath. The client embeds mGBA and steps it one
frame at a time. Each frame it reads a **snapshot** of what is true in the game (map,
player, NPCs, control mode, dialogue, menus) and sends **intents** ("go to this tile",
"talk to NPC 3", "pick option 1"), which a controller next to the emulator turns into
button presses. Battles and menus fall back to showing the GBA screen.

![3D layer with the 2D view as a minimap](docs/godot-3d.png)

```
Godot client (C#)                         Emerald.Bridge (C#)                       libmgba
 2D view / 3D layer  ── intents ──►  Controller -> keys ─────────────────────►  one frame
        ▲                                                                          │
        └──── Presentation ◄── events ◄── Snapshot ◄── memory (pokeemerald symbols) ┘
```

- Design of the bridge (contract, modes, intents, pathfinding):
  [docs/emerald-bridge.md](docs/emerald-bridge.md)
- The Godot client (views, running, extending the 3D layer):
  [docs/godot-client.md](docs/godot-client.md)

## Quick start

Requirements: `libmgba-dev` (mGBA 0.10+), .NET 8 SDK, and Godot 4.4 (.NET build).

```bash
sudo apt install libmgba-dev dotnet-sdk-8.0
make host                                    # host/libgbahost.so
make test                                    # C# bridge tests
godot --path godot                           # the demo (a built-in fake game, no ROM)
godot --path godot -- --rom emerald.gba --save emerald.sav
```

Left-click a tile to walk there (Shift = exact tile), right-click an NPC to talk, press
Space to advance text and 0–9 to answer a menu. Arrows/Z/X/Enter go straight to the game.
F3 switches between 2D and 3D, F5/F9 save/load a state, and Tab toggles 4× speed.

Using the bridge directly:

```csharp
using Emerald.Bridge;

using var host = EmeraldHost.Open("emerald.gba");
host.Submit(Intent.GoTo(10, 8));       // approximate targets snap to the nearest reachable tile
while (true)
{
    var r = host.Step();               // exactly one GBA frame
    // r.Snapshot.Player, r.Snapshot.Objects, r.Snapshot.Text, r.Events, r.Finished
}
```

The ROM isn't included. Without one, everything runs against `FakeEmerald`, which lays
out memory exactly like the real game and simulates enough of the overworld to test the
bridge.

## Layout

```
host/                   libgbahost.so: flat C API over libmgba (stepping, memory, savestates)
bridge/                 Emerald.Bridge: snapshot reader, grid + A*, controller, events, host, fake game
  data/bpee.json        symbols and constants from the decomp (tools/gen_emerald_data.py)
bridge.tests/           xUnit tests (fake game, plus libmgba on the test ROM)
godot/                  Godot 4.4 C# client: 2D view, optional 3D layer, GBA-screen fallback
testrom/                homebrew GBA ROM used by the real-core tests (prebuilt copy included)
tools/gen_emerald_data.py   regenerates bridge/data/bpee.json from the pokeemerald decomp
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

## Test ROM

`testrom/` is a small homebrew ROM (C, built with `gcc-arm-none-eabi`; `make rom`). The
C# tests use it to check the real core: stepping, memory reads, savestates, and that a
non-Emerald ROM is rejected.
