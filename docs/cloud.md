# Cloud containers

`tools/setup_cloud.sh` installs everything the project uses into a fresh Ubuntu 24.04
container, as root, so a cloud session (Claude Code on the web, CI) can build, test, lint, model
and record without fetching tools first:

| What | Where | For |
|---|---|---|
| g++ 13, CMake, Ninja, ccache, `libmgba-dev` | apt | `make client`, `make test`; with ccache, what was compiled before is reused |
| git, gcc, make, `libpng-dev`, `binutils-arm-none-eabi` | apt | `make rom` |
| Python 3 with numpy, Pillow and scipy | apt (pip if missing) | `tools/*.py`, `make maps`, the height solver |
| clang-format and clang-tidy 18, ruff and lizard (pinned) | apt, pip | `make lint`; the clone's pre-push hook (`core.hooksPath tools/git-hooks`) runs it |
| ffmpeg, Xvfb, Mesa | apt | screenshots (`xvfb-run godot ...`), `tools/record.sh` |
| Godot 4.7.2 (standard build) | `/opt/godot`, `godot` on PATH | running, importing, exporting |
| Godot 4.7.2 web and Linux export templates | `~/.local/share/godot/export_templates` | `make web`, desktop exports |
| Blender 4.5 LTS (portable) | `/opt/blender`, `blender` on PATH | `tools/blender/` (`blender -b --factory-startup -P ...`) |
| Emscripten 4.0.20 (emsdk) | `/opt/emsdk` | `make web` |

Emscripten is not put on PATH, because emsdk's own cmake, node and python would shadow the
system ones. Before `make web`, run `source /opt/emsdk/emsdk_env.sh` in that shell.

```bash
tools/setup_cloud.sh            # the tools only
tools/setup_cloud.sh --build    # then make rom and make godot (client build and asset import)
tools/setup_cloud.sh --ci       # tools only, without Blender, ffmpeg and the linters (CI, see docs/ci.md); add --no-emsdk to skip Emscripten
```

Each part is skipped when it is already there, so running it again takes a few seconds.
With `--build`, a failing build is reported but doesn't fail the script.

From scratch on a 4-core container it takes about 2.5 minutes. The downloads (Godot, its
templates, Blender, emsdk: about a minute) run alongside the ROM and client builds, and the
asset import starts as soon as Godot and the client are there. Building the ROM is the
longest part (about 2 minutes, a third of it agbcc on one core). The client build is short
because godot-cpp binds only the classes in `client/godot_build_profile.json`.

## Claude Code on the web

The environment's setup script (Settings, Cloud environment, the gear beside it, Setup
script) runs as root in the folder above the repository checkout:

```bash
#!/bin/bash
set -e
if [ -x gba3d/tools/setup_cloud.sh ]; then
  gba3d/tools/setup_cloud.sh --build
fi
```
