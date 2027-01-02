# Continuous integration

GitHub Actions (`.github/workflows/ci.yml`) builds and tests every pull request and every
push to main. The web build goes on GitHub Pages: main's at <https://isakalmq.se/gba3d/>
(isakalmq.github.io redirects there), and each open PR's as a preview at `/gba3d/pr-N/`,
linked in a comment on the PR. A `v*` tag makes a GitHub Release with the desktop and web
builds.

| Job | Runs on | Does |
|---|---|---|
| `lint` | PRs, main, tags | `tools/lint.sh` (as `make lint`): the AGENTS.md rules (`tools/check_rules.py`), function sizes (`tools/check_functions.py`), ruff and ruff format, and clang-format and clang-tidy on the C++ and bridge files the PR or push changed. No ROM or build: it reports in about a minute |
| `models` | PRs and pushes that change `tools/blender/` or `godot/assets/` | `tools/check_blender_exports.py`: re-exports the overworld, Littleroot and interior models with headless Blender and fails when a committed `.glb` isn't what its script makes now (compared as triangles, materials and nodes, since Blender versions write different bytes) |
| `test` | PRs, main, tags | `make rom`, `make test` (every suite) and `make client-test` |
| `data` | PRs, main, tags | `make rom`, `make check-data` (the generated game data must match its generators) and `make tools-test` (the Python tools' tests) |
| `sanitize` | PRs, main, tags | `make rom` and `make test-sanitize` (the bridge tests under ASan and UBSan) |
| `desktop` | PRs, main, tags | `make rom`, `make desktop`, a smoke run (the exported game boots the `RunningShoes` savestate in the 3D view under Xvfb for 300 frames and must exit cleanly with a picture on screen), the ROM check, and `gba3d-linux-x86_64.tar.gz` as an artifact (7 days) |
| `web` | PRs, main, tags | `make godot`, `make web` (with Blender, for the lighter characters: [web.md](web.md)), the ROM check, and the export as an artifact: `gba3d-web` (kept 90 days) or, on a PR, `gba3d-web-preview` (30 days, exported with the "Web preview" preset) |
| `viewer` | main, and PRs that change models, game data or the viewer | `make rom`, `make viewer` ([model-viewer.md](model-viewer.md)), `make viewer-check` (every model drawn in a headless Chrome), the ROM check, and the site as the artifact `gba3d-viewer` (main's 90 days, a PR's 30) |
| `maps` | main, and PRs that change the map tool | the client, `make viewer viewer-maps` (every map rendered in 3D), the map page tried in a headless Chrome, the ROM check, and the artifact `gba3d-maps` (main's 90 days, a PR's 30). No other check waits for it |
| `renders` | PRs that change `client/`, `native/`, `host/` or `godot/` | renders a set of outdoor maps in the 3D view with the PR's base and with the PR, both at once (`tools/render_diff.py`, three Godots a side, with the shaders' clock stopped so the pictures repeat exactly), compares them, uploads `gba3d-renders` (30 days) and comments the changed maps on the PR, linking the side-by-side pictures at `pr-N/renders/`. For information only: it never fails a PR for a changed picture |
| `already` | main | looks up whether the merged files already passed on their PR (below) |
| `passed` | PRs | when every job but `renders` and `maps` passed, notes the files that did, as the artifact `passed-<git tree>` |
| `pages` | a PR once its web build and viewer are done (also when the viewer failed), and when it closes; main once they are done, if its files passed on the PR | puts the whole site together and deploys it (`.github/actions/deploy-site`, below), then comments the preview's and the viewer's links on the PR |
| `pages-renders` | a PR once its renders and map tool are done, when it made either; main once its map tool is done and it went live | the same deploy again, with them |
| `pages-checked` | main, when its files hadn't passed on a PR, once every job passed | the same deploy |
| `release` | `v*` tags | checks both builds for the ROM again and publishes them as a GitHub Release: `gba3d-linux-x86_64.tar.gz` and `gba3d-web.zip` |

Those four and `web` run side by side, so a run takes as long as its slowest job. The first four
build with warnings as errors (`CMAKE_FLAGS=-DGBA3D_WERROR=ON`), and each builds the ROM for
itself (below).

A PR's run tests its merge with main. If main hasn't moved when the PR is merged, main gets
exactly those files (the same git tree), so its run doesn't test them again before going live:
`already` (`.github/scripts/passed_on_pr.py`) finds the PR's note, and only the web build and the
deploy run. When the push changed C or C++, the other jobs run too, without holding up the
deploy, because they fill the compiler caches new PRs start from. A PR merged after main moved
is tested on main as before.

The PR pass record, a fresh main deployment and a tagged release all require lint, model checks,
bridge and client tests, data checks, sanitizers and both builds to succeed. The desktop job
also runs `xvfb-run -a bash tools/test_render_output.sh` after import. It checks a successful
map render and deliberately blocks a PNG, a JSON sidecar and a screenshot to verify each
write failure reaches the calling process. The comparison job checks every requested map
and view, including output from an older base renderer.

To release, tag main and push the tag: `git tag v0.1.0 && git push origin v0.1.0`.

## The site and PR previews

With "GitHub Actions" as its source, Pages replaces the whole site on every deploy, so the
deploying jobs put it together each time (`.github/scripts/pages_site.py`): at the root the
`gba3d-web` build of the newest run on main that passed (or whose files had, on their PR), and in `pr-N/` the newest
`gba3d-web-preview` build of each open PR's branch. The model viewer goes next to each at `viewer/`, with the map tool in `viewer/maps/`. A closed PR's deploy leaves its preview
out. A site may hold 1 GB and a build is about 100 MB, a viewer 60 MB more and a map tool 60 MB (the first thing left out of a PR's preview when space runs short), so only the
most recently updated PRs (five to eight) get one; the comment says when a PR was left out.

Previews are exported with the custom feature `preview`, which gives them their own
`user://` (`config/custom_user_dir_name.preview` in `godot/project.godot`): on the shared
site, the browser keeps their stored ROM and save apart from the main build's.

A PR's preview is up as soon as its web build is, so its renders page shows the previous run's
pictures until this run's are done and deployed. Deploys queue (`queue: max`), so none cancels
another.

Publishing tries up to three times, 20 and 60 seconds apart: GitHub sometimes hasn't listed the
site's artifact yet when `deploy-pages` looks for it, which fails the job at once.

PRs from forks get no preview, since their runs have no token to deploy with. A PR's
preview uses that PR's own workflow, so a branch made before previews existed needs main
merged into it first.

## The desktop build

`make desktop` builds the client with mGBA compiled from source and linked in
(`-DGBA3D_BUNDLED_MGBA=ON`, as the web build does), so the release needs only glibc, not
libmgba. Godot's Linux export (preset "Linux" in `godot/export_presets.cfg`) puts
`gba3d.x86_64`, `gba3d.pck` and `libgba3d_client.so` in `build/linux`. Started without
`--rom`, an exported build opens the same start screen as the browser (`RomLauncher`): the
player picks their ROM, and a copy is kept in Godot's user data folder with the battery save.
Command-line options work as before after `--`: `./gba3d.x86_64 -- --rom emerald.gba --2d`.

Windows and macOS builds are not set up yet. Both need a `gba3d.gdextension` entry and a
runner of their own; macOS also needs signing to open without Gatekeeper warnings.

Tools come from `tools/setup_cloud.sh --ci` (the same script cloud sessions use, without
Blender, ffmpeg and the linters) through `.github/actions/setup`, with Godot, its templates and Emscripten kept in the
Actions cache.

## The ROM

The tests and renders need Emerald, so each job that uses it builds it (`.github/actions/rom`) from the pinned pret decomp (`tools/build_rom.sh`
checks its SHA-1). It must never be published:

- Only agbcc, the decomp's compiler, is cached. The decomp and the ROM are rebuilt every run,
  so the cache never holds a copy of the ROM. (The test savestates in `build/rom-states` are
  cached, by `test`; they hold the game's RAM and its 16-byte cartridge header, not the ROM.)
- Nothing under `build/` is uploaded except the web and desktop exports and the model viewer, and `tools/check_no_rom.py` fails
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
| apt packages | the runner image, `tools/setup_cloud.sh` | the package lists and `.deb`s, so a stalled Ubuntu mirror doesn't hold up a job |
| Blender (`models` and `web`, `.github/actions/blender`) | Blender version | |
| `build/rom-states` | `native/tests/rom.*`, `tools/build_rom.sh` | the real-ROM tests' starting states; the first run without them plays a new game |
| ccache, one for each job that compiles | the job's name, then the commit | compiled objects of godot-cpp, mGBA and our own sources, found by content |
| the asset import (`renders` only) | the git tree of `godot/` | `tools/import_state.sh`: saved by `web`, loaded by `renders` for both sides, so Godot imports only what differs |
| packed map renders (`maps` only) | the commit, else the newest | AVIF files named after the render they hold, so only changed pictures are packed again |
| sources, one for each job that compiles | the job's name, `native/CMakeLists.txt`, `client/CMakeLists.txt` | godot-cpp and mGBA's clones |

The CMake build folders are not cached: a checkout gives every source file a new time, so ninja
would build everything again, godot-cpp included. ccache compares contents instead. The Makefile
uses it wherever it is installed, so it speeds up local builds too: a clean build, a branch
switch or a worktree reuses what was compiled before.

The exports (`web`, `desktop`) never start from a cached import: the import also extracts the
models' textures next to them (ignored by git), and a restored `godot/.godot` makes Godot skip
that, so an export could ship without them. `tools/import_state.sh` keeps the two together, but
only the renders use it.

`renders` doesn't run on main, so a PR's first run starts from the `web` job's ccache there.

GitHub drops caches unused for 7 days, so the first run after a quiet week is slower.

## GitHub settings

GitHub Pages must use "GitHub Actions" as its source (Settings, Pages). For previews, the
`github-pages` environment must accept deployments from PRs too (Settings, Environments,
github-pages, Deployment branches and tags: "No restriction"); by default it only accepts main.
