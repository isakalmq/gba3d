# Cloud containers

`tools/setup_cloud.sh` installs everything the project uses into a fresh Ubuntu 24.04
container, as root, so a cloud session (Claude Code on the web, CI) can build, test, model
and record without fetching tools first:

| What | Where | For |
|---|---|---|
| g++ 13, CMake, Ninja, `libmgba-dev` | apt | `make client`, `make test` |
| git, gcc, make, `libpng-dev`, `binutils-arm-none-eabi` | apt | `make rom` |
| Python 3 with numpy and Pillow | apt | `tools/*.py`, `make maps` |
| ffmpeg, Xvfb, Mesa | apt | screenshots (`xvfb-run godot ...`), `tools/record.sh` |
| Godot 4.7.2 (standard build) | `/opt/godot`, `godot` on PATH | running, importing, exporting |
| Godot 4.7.2 web export templates | `~/.local/share/godot/export_templates` | `make web` |
| Blender 4.5 LTS (portable) | `/opt/blender`, `blender` on PATH | `tools/blender/` (`blender -b --factory-startup -P ...`) |
| Emscripten 4.0.20 (emsdk) | `/opt/emsdk` | `make web` |

Emscripten is not put on PATH, because emsdk's own cmake, node and python would shadow the
system ones. Before `make web`, run `source /opt/emsdk/emsdk_env.sh` in that shell.

```bash
tools/setup_cloud.sh            # the tools only
tools/setup_cloud.sh --build    # then make rom and make godot (client build and asset import)
```

Each part is skipped when it is already there, so running it again is cheap. With
`--build`, a failing build is reported but doesn't fail the script.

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
