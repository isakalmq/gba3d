# Notes for AI agents

gba3d plays Pokémon Emerald (US) through its own 2D/3D view while the real game runs
underneath in an embedded mGBA.

Before a larger change, read the docs for the part you are changing, not all of them. The
long ones have a heading per feature: list the headings (`grep '^#'`) and read the sections
you need.

- **The project's layout and quick start** — `README.md`
- **The bridge's contract** (snapshots, intents, modes) — `docs/emerald-bridge.md`
- **Reading something from Emerald's memory** — `docs/emerald-reader.md`
- **The client** (views, menus, water, lighting, sound) — `docs/godot-client.md`
- **Game data files** — `docs/game-data.md`; map objects and their models — `docs/objects.md`
- **Terrain heights** — `docs/height-solver.md`
- **The model viewer** (every model beside its original) — `docs/model-viewer.md`
- **The web build** — `docs/web.md`; CI and releases — `docs/ci.md`

## Versions

- **Godot 4.7.2**, the standard build (no .NET). Write code and scenes against this version.
  Compatibility (OpenGL) renderer.
- C++20 for the bridge (`native/`), its tests (doctest) and the client (`client/`, a
  GDExtension over godot-cpp, built against the 4.7 API), with g++ 13, CMake 3.24+ and
  Ninja; the host (`host/`) is C. There is no C# in the project any more.
- mGBA 0.10+ (`libmgba-dev`).

## Build, run, test

```bash
make rom                       # build/emerald.gba from the pret decomp (tools/build_rom.sh)
make client                    # godot/bin/libgba3d_client.so: the client, with the bridge linked in
make godot GODOT=godot         # import assets and register the extension; rerun after pulling
godot --path godot -- --rom build/emerald.gba --save emerald.sav
make test                      # the bridge tests (build/native/tests/bridge_tests); TEST_ARGS= passes doctest options
make client-test               # the client's tests that need no Godot (client/tests: Presentation, text icons, the terrain of every map)
make test-sanitize             # the bridge tests again under ASan and UBSan (build/native-sanitize)
make tools-test                # the Python tools' tests (height solver, map viewer, generated characters)
make data-tool                 # build/native/tools/gba3d-data: the bridge's map reading for the Python tools
make viewer SERVE=1            # the model viewer on http://localhost:8100 (docs/model-viewer.md)
make check-data                # regenerate bpee.json, heights_bpee.json, windows_bpee.json and fail on a diff
make viewer-maps               # the viewer's map tool: original maps beside 3D renders, every layer
make lint                      # seconds, no build: AGENTS.md rules, ruff, clang-format/clang-tidy on what changed
make check-fast                # lint + the bridge tests that need no ROM (about 15 s)
make check                     # lint + every test and the Python tools' tests (needs make rom)
```

ccache, when installed (`tools/setup_cloud.sh` does), makes a rebuild of unchanged sources take
seconds, also after a clean or in another worktree. The tests run in parallel processes
(`tools/run_tests.py`), so a test must not depend on another or write to a fixed path.

CI runs all of these, and builds with `CMAKE_FLAGS=-DGBA3D_WERROR=ON`: a warning in our own C++
fails the build. New CMake targets call `gba3d_warnings(target)` (`native/CMakeLists.txt`).

**Before every push, run `make check`** (or at least `make check-fast`) and fix what it reports.
The pre-push hook (`tools/git-hooks`, installed by `make hooks` and `tools/setup_cloud.sh`) runs
`make lint`, and CI's Lint job runs the same script, so a lint failure there is one you could
have caught locally. Each failure says which rule it is and how to fix it.

- `tools/check_rules.py` checks the rules below that a script can check (`--list` explains
  each). A deliberate exception goes in `tools/check_rules_allow.txt` with the reason, never as
  a comment in the source. When you add a rule here that can be checked by reading files, add
  it to the checker too.
- `tools/check_functions.py` fails on a function past 80 lines, 15 branches or 7 parameters. The
  older ones in `tools/function_limits.txt` may only shrink (`--update` after making one
  smaller); never add one there.
- **Data with several shapes is a `std::variant`**, one struct per shape with only the fields it
  uses, not one struct with flags that exclude each other. Handle it with overloads or a
  `switch` over an enum without a `default`, so the compiler finds a case you forgot.
- **JSON is read into typed structs once, where it is loaded**, through `native/src/decode.hpp`
  (`fields(Tag<T>)`, `names(Tag<E>)`): unknown keys and wrong types are errors. Don't pass
  `Json` around or look keys up elsewhere.
- Formatting is `.clang-format` (clang-format 18) and `ruff format` (`ruff.toml`), and the whole
  tree follows it: run `clang-format -i` on the C and C++ files you change (`make lint` prints
  the command) and `ruff format` for Python.
- `.clang-tidy` lists the bug-finding checks the lint runs on changed bridge files. Fix the
  code rather than silencing a finding; if a check is wrong for this project, turn it off
  in `.clang-tidy` with a comment saying why.
- A change to what the 3D view draws gets before and after pictures on its PR (CI's `renders`
  job, `tools/render_diff.py`). Look at them: a change meant for one map can change another.
  The script's docstring shows how to make the same pictures locally.
- **Review your own diff before opening a PR**: run a code review on it (the `/code-review`
  skill, or read it cold as a reviewer would) and fix what it finds. Check especially that
  tests take their expected values from the decomp, not from the bridge's output, and that
  no game-specific fact went into general code.

In a fresh cloud container, `tools/setup_cloud.sh --build` installs all of this (Godot, Blender,
Emscripten in `/opt/emsdk`, the ROM toolchain, ffmpeg, Xvfb) and builds the ROM and client;
see `docs/cloud.md`.

The tests are in `native/tests`. The real-ROM tests (`rom_tests.cpp`, suite `rom`) run on
`build/emerald.gba` or `EMERALD_ROM`, and fail when there is no ROM: run `make rom` first.
They start from savestates `rom_states` reaches by playing a new game (`RomPlay`, in
`rom.cpp`) and caches in `build/rom-states`; bump `rom_states::Version` when you change a
route. The cartridge clock runs on emulated time from a fixed moment (`gh_set_clock`;
`EMERALD_TEST_CLOCK` overrides it, in Unix seconds), so time-based events (Match Call) don't
depend on when the tests run. The ROM and the states are never committed. Late-game tests (Match Call, Fly) start from a finished
game instead, `rom_states::finished()`: the battery save `native/tests/saves/emerald_finished.sav`,
which is committed (`EMERALD_FINISHED_SAVE` overrides it). The suites `core`, `video` and `data`
need no ROM.

## Architecture rules

- The bridge is C++ in `native/src` (namespace `emerald`), a static library with the game
  data compiled in (`native/CMakeLists.txt`). Write bridge logic there. It has no Godot
  dependency; keep it that way so the bridge stays testable and reusable. The client
  (`client/src`, namespace `gba3d`) links it directly.
- Views (`MapView2D`, `WorldView3D`) never touch the emulator or keep game state. They
  read the Presentation's tracks and the host's grid. `Presentation` is the only
  client-side state, and it is purely visual.
- The client binds only the Godot classes listed in `client/godot_build_profile.json` (a
  godot-cpp build profile, which makes the client build about four times faster). After
  including a new `godot_cpp/classes/*.hpp`, run `tools/gen_godot_build_profile.py`; until
  then the build fails on the missing header.
- Godot extension classes need names Godot doesn't use already (Godot has a `World3D`),
  and register them with `GDREGISTER_RUNTIME_CLASS` so they don't run in the editor.
- Game truth flows up as snapshots; requests go down as raw keys or intents that the
  `Controller` turns into button presses. Don't write to game memory to make things
  happen.
- Test the bridge against the real game: when it starts reading something new, add a
  real-ROM test in `native/tests/rom_tests.cpp`, from a `rom_states` checkpoint (add one if
  none fits). Expected values come from the decomp (map data, scripts), not from the
  bridge's output. There is no fake game: don't add one.
- `native/data/bpee.json` is generated by `tools/gen_emerald_data.py` from the
  pokeemerald decomp. Regenerate it; don't hand-edit it. The same goes for the client's
  window styles, `godot/assets/ui/windows_bpee.json` (`tools/gen_window_styles.py`).
- The Python tools don't copy the bridge's logic: what the bridge already does (reading maps
  from a ROM, filling in ground classes) they get from `gba3d-data` (`native/tools`,
  `tools/mapviewer/bridge.py`). Add a command there rather than a second implementation.
- Game information goes in the game's data files, and code only reads them
  (`docs/game-data.md`). What a metatile behaviour means (a door, a ledge, tall grass) is
  its class in `native/data/tiles_<game>.json` (`emerald::Tiles`): never match on a
  behaviour's name in code.
- Window looks (dialogue box, menus) come from per-game style data, and which window
  follows the player's FRAME option is per game too. Don't hard-code frame colours in views.
- The client also builds for the web (`docs/web.md`): keep `client/` and `native/` free of
  threads and thread-local storage, and don't rely on catching C++ exceptions there (the web
  build aborts on a throw).

## Long-term goal: other Pokémon games

The project will eventually need to support other Pokémon games, not just Emerald
(for example FireRed/LeafGreen, Ruby/Sapphire, and maybe other generations). Keep that
in mind when making design decisions:

- Keep game-specific knowledge (addresses, struct layouts, enums, map/object names,
  text encoding, step timings, sprite-to-model mappings) in data or in clearly
  game-specific classes, not spread through general code.
- Prefer contracts that describe Pokémon games in general (snapshot, intents, map
  grid, events) over ones shaped around Emerald quirks. Where an Emerald detail has to
  leak through, isolate it so a second game can supply its own.
- Make the emulator/core layer (`host/`, `native/src/memory.hpp`) independent of which game runs.
- Don't rename or restructure for this ahead of time. Just avoid choices that would
  make adding a second game harder, and point out when a change bakes in an
  Emerald-only assumption.

## Assets

Third-party models are CC0 (Kenney, Quaternius); credit new ones in the README.
Custom models such as Littleroot's house are built from code in `tools/blender/`.
Change the script, not the exported files, and re-export: CI's `models` job
(`tools/check_blender_exports.py`) fails when a committed model isn't what its script makes.

### Modeling

Use the [architectural style guide](tools/blender/overworld/README.md#architectural-style)
for building proportions, bevels, palette, materials and lighting. Review at gameplay
zoom with the player and neighbouring models visible.

- **Outdoor buildings** — [model-building](.claude/skills/model-building/SKILL.md)
  covers the Blender workflow, [metatile mapping](docs/objects.md) and in-game checks.
- **Rooms and furniture** — [model-location](.claude/skills/model-location/SKILL.md)
  covers screenshot analysis, interaction tiles and the [interior kit](tools/blender/interior/README.md).
- **People** — use the [character generator guide](docs/character-generator.md)
  for recipes, animation and sprite matching.
