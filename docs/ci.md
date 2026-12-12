# Continuous integration

GitHub Actions (`.github/workflows/ci.yml`) builds and tests every pull request and every
push to main. Main also publishes the web build to GitHub Pages:
<https://isakalmq.github.io/gba3d/>.

| Job | Runs on | Does |
|---|---|---|
| `test` | PRs, main | `make rom`, `make test` (every suite), `make godot`, and a smoke run: the client boots the `RunningShoes` savestate in the 3D view under Xvfb for 300 frames and must exit cleanly with a picture on screen |
| `web` | PRs, main | `make godot`, `make web`, the ROM check, and the export as the `gba3d-web` artifact (kept 7 days, so a PR's build can be tried) |
| `pages` | main | deploys the `web` job's export to GitHub Pages, once `test` and `web` pass |

Tools come from `tools/setup_cloud.sh --ci` (the same script cloud sessions use, without
Blender) through `.github/actions/setup`, with Godot, its templates and Emscripten kept in the
Actions cache.

## The ROM

The tests need Emerald, so `test` builds it from the pinned pret decomp (`tools/build_rom.sh`
checks its SHA-1). It must never be published:

- Only agbcc, the decomp's compiler, is cached. The decomp and the ROM are rebuilt every run,
  so the cache never holds a copy of the ROM. (The test savestates in `build/rom-states` are
  cached; they hold the game's RAM and its 16-byte cartridge header, not the ROM.)
- Nothing under `build/` is uploaded except the web export, and `tools/check_no_rom.py` fails
  the job if anything uploaded is a known ROM or holds a GBA cartridge header of a supported
  game (also inside zips). Run it on any new upload or release archive.
- Players bring their own ROM: the web build asks for it on its start screen and keeps it in
  the browser.

## Caches

| Cache | Key | Notes |
|---|---|---|
| Godot, web and Linux templates | Godot version | about 1 GB |
| Emscripten (`web` only) | emsdk version | |
| agbcc | `tools/build_rom.sh` | the decomp's compiler builds on one core |
| `build/rom-states` | `native/tests/rom.*`, `tools/build_rom.sh` | the real-ROM tests' starting states; the first run without them plays a new game |
| `build/native`, `build/client`, `build/web-client` | CMake files and the godot-cpp build profile, then the commit | godot-cpp and mGBA aren't rebuilt; our own sources are |
| `godot/.godot` | `godot/project.godot` and `godot/assets/**` | imported assets |

GitHub drops caches unused for 7 days, so the first run after a quiet week is slower.

## GitHub settings

GitHub Pages must use "GitHub Actions" as its source (Settings, Pages). The `github-pages`
environment only accepts deployments from main.
