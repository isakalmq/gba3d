# Godot client (C#)

The game client for the Emerald bridge. It runs the real game in-process and shows it
as a simple 2D top-down view, with an optional 3D layer on top. Godot 4.4 (.NET build),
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
  MapFeatures.cs   trees, flowers, signs and tall grass found in the grid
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
  src/PlayerModel.cs   the animated player character (Idle / Walk / Run)
  assets/kenney_nature/  Kenney Nature Kit models (CC0): trees, flowers, bushes, grass, sign
  assets/quaternius_characters/  Quaternius animated characters (CC0): the player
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
timed to the game's step lengths (16 frames walking, 8 running, 32 for a ledge jump),
and snaps on warps and map changes. Any new view, such as real 3D models, reads the same
tracks, so all views always agree.

To add 3D content, work in `World3D`: tiles come from `MapGrid` (rebuilt when
`Host.GridVersion` changes, i.e. on map load or a runtime tile change), and people come
from `Presentation.Tracks` (`GfxId` says which character).

## Player model

In 3D the player is a rigged, animated character from Quaternius's
[Ultimate Animated Character Pack](https://quaternius.com/packs/ultimatedanimatedcharacter.html)
(CC0, `assets/quaternius_characters/`): `Casual2_Male` for the boy and `Casual_Female`
for the girl, picked from `gPlayerAvatar.gender` in the save. Colours are overridden
per material in `PlayerModel.cs` (the pack's skin is near-black in this export; the
outfits get red tops in the spirit of the GBA sprites). NPCs are still capsules.

The animation follows the real movement, not the keyboard. The player's `Presentation`
track says when a step started and how long it lasts, so `PlayerModel` plays `Walk`
during a 16-frame step, `Run` during an 8-frame step and `Jump` during a ledge hop, with
playback speed matched to the step length. It returns to `Idle` once the player has
stood still for 4 frames, so back-to-back steps don't flicker. The body turns smoothly
toward the facing direction. The status panel shows the current animation (`anim Walk`).

`--player-model NAME` forces another model from that folder, and `--gender 1` starts the
demo as the girl.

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
the town looks the same every time. Buildings are still boxes and people capsules.

To try another pack, drop GLB files into `assets/` and change the model names at the
top of the prop section in `World3D.cs`.

## Running

```bash
sudo apt install libmgba-dev dotnet-sdk-8.0     # plus Godot 4.4 .NET from godotengine.org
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
| `--zoom F` | 3D camera distance (1 = default; the mouse wheel changes it too) |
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

- Verified here: the bridge tests (fake game plus libmgba on the homebrew ROM), and the
  client running against the demo, in 2D and 3D, with keyboard-style movement,
  dialogue, the battle fallback and map connections. The client also loads libgbahost and rejects a
  non-Emerald ROM with a clear message.
- Not verified by me: the client with a real Emerald ROM. `RomTests.cs` runs the
  bridge against one when `EMERALD_ROM` / `EMERALD_STATE` are set.
- Not done: audio, native battle/menu UI, models for buildings and NPCs.
