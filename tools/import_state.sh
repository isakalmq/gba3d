#!/usr/bin/env bash
# Saves what Godot's asset import made (godot/.godot and the textures it extracts next to the
# models) and loads it into another checkout, where `make godot` then imports only the assets
# that differ: seconds instead of most of a minute.
#
#   tools/import_state.sh save TAR              # from this checkout, after `make godot`
#   tools/import_state.sh load TAR [CHECKOUT]   # default CHECKOUT: this one; before `make godot`
#
# Both parts belong together: with .godot alone Godot skips extracting the textures, and an
# export then lacks them (docs/ci.md).
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
case "${1:-}" in
save)
    tar="$(realpath -m "${2:?which file to write}")"
    cd "$root"
    mkdir -p "$(dirname "$tar")"
    { echo godot/.godot; git ls-files --others --ignored --exclude-standard godot/assets; } | tar -cf "$tar" -T -
    ;;
load)
    tar -xf "${2:?which file to read}" -C "${3:-$root}"
    ;;
*)
    sed -n '2,/^set /{/^#/s/^# \{0,1\}//p}' "$0"
    exit 2
    ;;
esac
