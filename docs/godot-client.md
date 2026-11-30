# Godot client (C#)

The game client for the Emerald bridge. It runs the real game in-process and shows it
as a simple 2D top-down view, with an optional 3D layer on top. Godot 4.4 (.NET build),
C#, Compatibility (OpenGL) renderer.

![2D view](godot-2d.png)
![3D layer with the 2D view as a minimap](godot-3d.png)

## Layout

```
bridge/          Emerald.Bridge: C# port of emerald/ (no Godot dependency)
  Core.cs          P/Invoke over host/libgbahost.so (libmgba), ICore interface
  EmeraldData.cs   symbols/constants (embeds emerald/data/bpee.json)
  Snapshot.cs      memory -> Snapshot (mode, player, NPCs, text, menu, battle)
  MapGrid.cs       live collision grid + A*
  Controller.cs    intents -> buttons (closed loop)
  Events.cs        snapshot diff -> events
  EmeraldHost.cs   frame-locked loop
  FakeEmerald.cs   ROM-free stand-in (tests, demo)
bridge.tests/    xUnit tests (port of tests/test_emerald.py + real-core tests)
godot/           the Godot project
  src/GameSession.cs   owns the emulator; one GBA frame per physics tick (60 Hz)
  src/Presentation.cs  shared visual state: interpolated positions between tiles
  src/MapView2D.cs     the simple 2D view (also used as the minimap)
  src/World3D.cs       the optional 3D layer
  src/GbaScreen.cs     the GBA's own screen (side panel; full-size in SCREEN mode)
  src/Hud.cs           status text
  src/Main.cs          builds the UI, switches views, command line
```

The Python package (`emerald/`) stays as the reference implementation and test bed.
The C# bridge mirrors it file by file, and the tests mirror each other, so a behaviour
change should land in both.

## How the views fit together

```
GameSession._PhysicsProcess (60 Hz)
    Host.Step(raw keys)            -> one GBA frame, Snapshot, events
    Presentation.Update(result)    -> per-object tracks: from/to tile, start frame, duration
views (_Process, any frame rate)
    MapView2D / World3D read Presentation.Tracks[i].At(RenderFrame) and Host.Grid
    clicks -> Session.Submit(Intent.GoTo / Intent.Interact)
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
| `--intents "goto:18,12;interact:1;text;choose:0;wait:60;view3d"` | run intents in order (scripting, tests) |
| `--frames N --screenshot PATH` | quit after N frames, saving a screenshot |

Controls: left-click walks (Shift = exact tile), right-click talks / interacts, Space
advances text, 0–9 answers a menu, arrows/Z/X/Enter/Backspace/A/S are raw GBA input,
Tab toggles 4× speed, F3 switches 2D/3D.

Headless screenshot (as used for the images above):

```bash
xvfb-run -a godot --path godot --rendering-driver opengl3 -- --3d --frames 330 \
    --intents "interact:1" --screenshot out.png
```

## Status

- Verified here: the bridge tests (fake game plus libmgba on the homebrew ROM), and the
  client running against the demo, in 2D and 3D, with walking, dialogue, the battle
  fallback and map connections. The client also loads libgbahost and rejects a
  non-Emerald ROM with a clear message.
- Not verified: the client with a real Emerald ROM. It uses the same bridge as the
  Python debug view, which you have run, but the C# port itself hasn't met the real game.
- Not done: audio, native battle/menu UI, real art.
