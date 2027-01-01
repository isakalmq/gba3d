#!/usr/bin/env bash
# Installs everything gba3d needs into a fresh Ubuntu 24.04 container (as root), so cloud
# sessions can build, test, model and record without downloading tools first:
#
#   apt:      C++20 toolchain, CMake, Ninja, ccache, libmgba-dev, the ROM's toolchain (git, gcc, make,
#             libpng-dev, binutils-arm-none-eabi), Python 3 with numpy and Pillow, ffmpeg,
#             Xvfb and Mesa (screenshots and recordings), the libraries Blender and Godot load
#   godot     Godot 4.7.2 (standard build) in /opt/godot, and its web export templates
#   blender   Blender 4.5 LTS (portable) in /opt/blender, for tools/blender/ (blender -b ...)
#   emsdk     Emscripten 4.0.20 in /opt/emsdk, for `make web` (source /opt/emsdk/emsdk_env.sh)
#   linters   clang-format, clang-tidy and ruff for `make lint`, and the pre-push hook that runs it
#
#   tools/setup_cloud.sh            # tools only
#   tools/setup_cloud.sh --build    # then also make rom, make client and the asset import
#   tools/setup_cloud.sh --ci       # tools only, without Blender, ffmpeg and the linters (GitHub Actions: .github/)
#   tools/setup_cloud.sh --ci --no-emsdk    # ... and without Emscripten
#
# Safe to run again: each part is skipped when it is already installed. The cloud
# environment's setup script calls this from the repository (docs/cloud.md).
set -euo pipefail

GODOT_VERSION=4.7.2
BLENDER_VERSION=4.5.17
EMSDK_VERSION=4.0.20
# The linters (tools/lint.sh): clang-format and clang-tidy from apt, ruff and lizard from PyPI. Their
# versions decide formatting, so CI and every session use these.
CLANG_VERSION=18
RUFF_VERSION=0.17.8
LIZARD_VERSION=1.26.3

root="$(cd "$(dirname "$0")/.." && pwd)"
build=""
ci=""
emsdk=1
for opt in "$@"; do
    case "$opt" in
        --build) build=1 ;;
        --ci) ci=1 ;;
        --no-emsdk) emsdk="" ;;
        *) echo "usage: $0 [--build] [--ci] [--no-emsdk]" >&2; exit 2 ;;
    esac
done
export DEBIAN_FRONTEND=noninteractive

step() { echo "== setup_cloud: $*"; }

# Downloads URL into a fresh temporary directory and prints the file's path.
fetch() {   # url
    local dir
    dir="$(mktemp -d)"
    curl -fsSL --retry 4 --retry-delay 5 -o "$dir/${1##*/}" "$1"
    echo "$dir/${1##*/}"
}

# Where to keep the package lists and .debs between runs (CI: .github/actions/setup). With them
# there, nothing is downloaded: Ubuntu's mirror has stalled CI jobs for ten minutes.
APT_KEEP="${APT_KEEP:-}"
apt_opts=(-qq -o Acquire::Retries=3 -o Acquire::http::Timeout=20 -o Acquire::https::Timeout=20)
if [ -n "$APT_KEEP" ]; then
    mkdir -p "$APT_KEEP/lists/partial" "$APT_KEEP/archives/partial"
    apt_opts+=(-o "Dir::State::Lists=$APT_KEEP/lists" -o "Dir::Cache::Archives=$APT_KEEP/archives")
fi

# Runs an apt-get command that only downloads, and starts it again when it takes over two
# minutes. apt keeps what it already fetched. The last try has no limit, for a slow connection.
apt_download() {   # apt-get arguments...
    timeout -k 5 120 apt-get "${apt_opts[@]}" "$@" || timeout -k 5 120 apt-get "${apt_opts[@]}" "$@" ||
        apt-get "${apt_opts[@]}" "$@"
}

step "apt packages"
packages=(
    git curl ca-certificates unzip xz-utils build-essential g++ cmake ninja-build ccache pkg-config
    libmgba-dev libpng-dev binutils-arm-none-eabi
    python3 python3-numpy python3-pil python3-scipy
    xvfb xauth libgl1 libgl1-mesa-dri libegl1 libglu1-mesa
    libxi6 libxxf86vm1 libxfixes3 libxrender1 libxkbcommon0 libxkbcommon-x11-0 libsm6 libice6
    libxcursor1 libxinerama1 libxrandr2 libfontconfig1 libdbus-1-3 libasound2t64 libpulse0
)
[ -n "$ci" ] || packages+=(ffmpeg mesa-utils)
apt_install=(apt-get "${apt_opts[@]}" install -y --no-install-recommends)
if ! { [ -n "$APT_KEEP" ] && [ -f "$APT_KEEP/complete" ] && "${apt_install[@]}" --no-download "${packages[@]}"; }; then
    apt_download update
    apt_download install -y --no-install-recommends --download-only "${packages[@]}"
    "${apt_install[@]}" "${packages[@]}"
    [ -z "$APT_KEEP" ] || touch "$APT_KEEP/complete"
fi
# tools/ scripts run as python3; when another python3 comes first on PATH, give it the same modules
# (scipy: the height solver, tools/heights)
if ! python3 -c 'import numpy, PIL, scipy' 2>/dev/null; then
    python3 -m pip install -q numpy pillow scipy || echo "setup_cloud: pip install numpy pillow scipy failed" >&2
fi

# CI's lint job installs its own
if [ -z "$ci" ]; then
    step "linters"
    apt-get install -y -qq --no-install-recommends clang-format-$CLANG_VERSION clang-tidy-$CLANG_VERSION
    if [ "$(ruff --version 2>/dev/null)" != "ruff $RUFF_VERSION" ]; then
        python3 -m pip install -q --break-system-packages "ruff==$RUFF_VERSION" 2>/dev/null ||
            python3 -m pip install -q "ruff==$RUFF_VERSION" || echo "setup_cloud: pip install ruff failed" >&2
    fi
    if [ "$(lizard --version 2>/dev/null)" != "$LIZARD_VERSION" ]; then
        python3 -m pip install -q --break-system-packages "lizard==$LIZARD_VERSION" 2>/dev/null ||
            python3 -m pip install -q "lizard==$LIZARD_VERSION" || echo "setup_cloud: pip install lizard failed" >&2
    fi
    # `make lint` before every push (tools/git-hooks/pre-push), in the clone this script belongs to
    git -C "$root" config core.hooksPath tools/git-hooks
fi

# The four installs download and unpack (network and one core each), and the ROM and client
# builds compile (every core): run them all at once, each logging to its own file.
logs="$(mktemp -d)"
jobs=()
run() {   # name command...: in the background, logged to $logs/name.log
    local name="$1"; shift
    ( set -euo pipefail; "$@" ) >"$logs/$name.log" 2>&1 &
    jobs+=("$name:$!")
}

godot_dir=/opt/godot/$GODOT_VERSION
godot_bin=$godot_dir/Godot_v${GODOT_VERSION}-stable_linux.x86_64
godot_url=https://github.com/godotengine/godot/releases/download/${GODOT_VERSION}-stable/Godot_v${GODOT_VERSION}-stable
install_godot() {
    local zip; zip="$(fetch "${godot_url}_linux.x86_64.zip")"
    mkdir -p "$godot_dir"
    unzip -q -o "$zip" -d "$godot_dir"
    rm -rf "$(dirname "$zip")"
}
[ -x "$godot_bin" ] || run godot install_godot

# Only the web and Linux x86_64 templates: the whole .tpz is 1.3 GB unpacked, and nothing here
# exports for other platforms.
templates="${HOME:-/root}/.local/share/godot/export_templates/${GODOT_VERSION}.stable"
install_templates() {
    local tpz; tpz="$(fetch "${godot_url}_export_templates.tpz")"
    mkdir -p "$templates"
    unzip -q -o -j "$tpz" 'templates/web*' 'templates/linux_*.x86_64' 'templates/version.txt' -d "$templates"
    rm -rf "$(dirname "$tpz")"
}
[ -f "$templates/web_dlink_nothreads_release.zip" ] && [ -f "$templates/linux_release.x86_64" ] ||
    run templates install_templates

blender_dir=/opt/blender/blender-${BLENDER_VERSION}-linux-x64
install_blender() {
    local tarball
    tarball="$(fetch "https://download.blender.org/release/Blender${BLENDER_VERSION%.*}/blender-${BLENDER_VERSION}-linux-x64.tar.xz")"
    mkdir -p /opt/blender
    tar -xJf "$tarball" -C /opt/blender
    rm -rf "$(dirname "$tarball")"
}
[ -n "$ci" ] || [ -x "$blender_dir/blender" ] || run blender install_blender

install_emsdk() {
    [ -d /opt/emsdk/.git ] || git clone -q --depth 1 https://github.com/emscripten-core/emsdk.git /opt/emsdk
    /opt/emsdk/emsdk install "$EMSDK_VERSION"
    /opt/emsdk/emsdk activate "$EMSDK_VERSION"
}
[ -z "$emsdk" ] || grep -qs "$EMSDK_VERSION" /opt/emsdk/upstream/emscripten/emscripten-version.txt || run emsdk install_emsdk

# The ROM and the client side by side: the ROM's compiler (agbcc) builds on one core.
if [ -n "$build" ]; then
    run rom make -C "$root" rom
    run client make -C "$root" client
fi

failed=""
waited=" "
wait_for() {   # names...: wait for those jobs (all when none are named), report each
    local job name
    for job in "${jobs[@]}"; do
        name="${job%%:*}"
        [[ "$waited" != *" $name "* ]] || continue
        [ $# -eq 0 ] || [[ " $* " == *" $name "* ]] || continue
        waited="$waited$name "
        if wait "${job#*:}"; then
            step "$name done after ${SECONDS}s"
        else
            echo "setup_cloud: $name failed:" >&2
            tail -20 "$logs/$name.log" >&2
            failed="$failed $name"
        fi
    done
}

# Importing needs Godot and the client, not the rest: start it as soon as those are there.
if [ -n "$build" ]; then
    wait_for godot client
    if [ -x "$godot_bin" ] && [[ " $failed " != *" client "* ]]; then
        run import make -C "$root" godot GODOT="$godot_bin"
    fi
fi
wait_for
ln -sf "$godot_bin" /usr/local/bin/godot
[ -n "$ci" ] || ln -sf "$blender_dir/blender" /usr/local/bin/blender

step "versions"
echo "godot $(godot --version 2>/dev/null | head -1)"
[ -n "$ci" ] || echo "blender $(blender --version 2>/dev/null | head -1)"
[ -z "$emsdk" ] || echo "emcc $(cat /opt/emsdk/upstream/emscripten/emscripten-version.txt 2>/dev/null)"
rm -rf "$logs"

# A missing tool fails the script (and the container); a failing build doesn't.
# The builds are best effort: a branch that doesn't build must not stop the container from starting.
failed="${failed/ rom/}"
failed="${failed/ client/}"
failed="${failed/ import/}"
[ -z "$failed" ] || { echo "setup_cloud: failed:$failed" >&2; exit 1; }
step "done"
