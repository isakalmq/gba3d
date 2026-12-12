#!/usr/bin/env bash
# Installs everything gba3d needs into a fresh Ubuntu 24.04 container (as root), so cloud
# sessions can build, test, model and record without downloading tools first:
#
#   apt:      C++20 toolchain, CMake, Ninja, libmgba-dev, the ROM's toolchain (git, gcc, make,
#             libpng-dev, binutils-arm-none-eabi), Python 3 with numpy and Pillow, ffmpeg,
#             Xvfb and Mesa (screenshots and recordings), the libraries Blender and Godot load
#   godot     Godot 4.7.2 (standard build) in /opt/godot, and its web export templates
#   blender   Blender 4.5 LTS (portable) in /opt/blender, for tools/blender/ (blender -b ...)
#   emsdk     Emscripten 4.0.20 in /opt/emsdk, for `make web` (source /opt/emsdk/emsdk_env.sh)
#
#   tools/setup_cloud.sh            # tools only
#   tools/setup_cloud.sh --build    # then also make rom, make client and the asset import
#
# Safe to run again: each part is skipped when it is already installed. The cloud
# environment's setup script calls this from the repository (docs/cloud.md).
set -euo pipefail

GODOT_VERSION=4.7.2
BLENDER_VERSION=4.5.17
EMSDK_VERSION=4.0.20

root="$(cd "$(dirname "$0")/.." && pwd)"
build=""
[ "${1:-}" = --build ] && build=1
export DEBIAN_FRONTEND=noninteractive

step() { echo "== setup_cloud: $*"; }

# Downloads URL into a fresh temporary directory and prints the file's path.
fetch() {   # url
    local dir
    dir="$(mktemp -d)"
    curl -fsSL --retry 4 --retry-delay 5 -o "$dir/${1##*/}" "$1"
    echo "$dir/${1##*/}"
}

step "apt packages"
apt-get update -q
apt-get install -y -q --no-install-recommends \
    git curl ca-certificates unzip xz-utils build-essential g++ cmake ninja-build pkg-config \
    libmgba-dev libpng-dev binutils-arm-none-eabi \
    python3 python3-numpy python3-pil \
    ffmpeg xvfb xauth mesa-utils libgl1 libgl1-mesa-dri libegl1 libglu1-mesa \
    libxi6 libxxf86vm1 libxfixes3 libxrender1 libxkbcommon0 libxkbcommon-x11-0 libsm6 libice6 \
    libxcursor1 libxinerama1 libxrandr2 libfontconfig1 libdbus-1-3 libasound2t64 libpulse0
# tools/ scripts run as python3; when another python3 comes first on PATH, give it the same modules
if ! python3 -c 'import numpy, PIL' 2>/dev/null; then
    python3 -m pip install -q numpy pillow || echo "setup_cloud: pip install numpy pillow failed" >&2
fi

godot_dir=/opt/godot/$GODOT_VERSION
godot_bin=$godot_dir/Godot_v${GODOT_VERSION}-stable_linux.x86_64
if [ ! -x "$godot_bin" ]; then
    step "Godot $GODOT_VERSION"
    zip="$(fetch "https://github.com/godotengine/godot/releases/download/${GODOT_VERSION}-stable/Godot_v${GODOT_VERSION}-stable_linux.x86_64.zip")"
    mkdir -p "$godot_dir"
    unzip -q -o "$zip" -d "$godot_dir"
    rm -rf "$(dirname "$zip")"
fi
ln -sf "$godot_bin" /usr/local/bin/godot

# Only the web templates: the whole .tpz is 1.3 GB unpacked, and nothing here exports for other platforms.
templates="${HOME:-/root}/.local/share/godot/export_templates/${GODOT_VERSION}.stable"
if [ ! -f "$templates/web_dlink_nothreads_release.zip" ]; then
    step "Godot $GODOT_VERSION web export templates"
    tpz="$(fetch "https://github.com/godotengine/godot/releases/download/${GODOT_VERSION}-stable/Godot_v${GODOT_VERSION}-stable_export_templates.tpz")"
    mkdir -p "$templates"
    unzip -q -o -j "$tpz" 'templates/web*' 'templates/version.txt' -d "$templates"
    rm -rf "$(dirname "$tpz")"
fi

blender_dir=/opt/blender/blender-${BLENDER_VERSION}-linux-x64
if [ ! -x "$blender_dir/blender" ]; then
    step "Blender $BLENDER_VERSION"
    tarball="$(fetch "https://download.blender.org/release/Blender${BLENDER_VERSION%.*}/blender-${BLENDER_VERSION}-linux-x64.tar.xz")"
    mkdir -p /opt/blender
    tar -xJf "$tarball" -C /opt/blender
    rm -rf "$(dirname "$tarball")"
fi
ln -sf "$blender_dir/blender" /usr/local/bin/blender

if [ ! -f /opt/emsdk/.emscripten ] || ! grep -qs "$EMSDK_VERSION" /opt/emsdk/upstream/emscripten/emscripten-version.txt; then
    step "Emscripten $EMSDK_VERSION"
    [ -d /opt/emsdk/.git ] || git clone -q --depth 1 https://github.com/emscripten-core/emsdk.git /opt/emsdk
    /opt/emsdk/emsdk install "$EMSDK_VERSION" >/tmp/emsdk-install.log 2>&1 || { tail -20 /tmp/emsdk-install.log >&2; exit 1; }
    /opt/emsdk/emsdk activate "$EMSDK_VERSION" >/dev/null
fi

step "versions"
echo "godot $(godot --version 2>/dev/null | head -1)"
echo "blender $(blender --version 2>/dev/null | head -1)"
echo "emcc $(cat /opt/emsdk/upstream/emscripten/emscripten-version.txt)"

if [ -n "$build" ]; then
    # Best effort: a branch that doesn't build must not stop the container from starting.
    step "make rom"
    (cd "$root" && make rom) || echo "setup_cloud: make rom failed" >&2
    step "make client and import"
    (cd "$root" && make godot GODOT=godot) || echo "setup_cloud: make godot failed" >&2
fi
step "done"
