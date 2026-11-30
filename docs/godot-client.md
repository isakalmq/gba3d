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
  MapGrid.cs       live map grid (collision, elevation, behavior)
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
from `Presentation.Tracks` (`GfxId` says which character). The current boxes and
capsules are placeholders for real meshes.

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
| `--intents "hold:right,40;hold:up+b,16;interact:1;text;choose:0;wait:60;view3d"` | scripted input in order: `hold:` holds buttons like the keyboard, the rest are intents (scripting, tests) |
| `--frames N --screenshot PATH` | quit after N frames, saving a screenshot |

Controls: arrows move (hold X to run), Z is A, X is B, Enter is Start, Backspace is
Select, A/S are L/R, all passed straight to the game. Right-click an NPC or tile next to
the player to talk to it, Space advances text, 0–9 answers a menu, Tab toggles 4× speed,
F3 switches 2D/3D.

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
- Not done: audio, native battle/menu UI, real art.
