#!/usr/bin/env bash
# Run under xvfb-run after importing Godot assets. A directory at a destination
# reliably blocks a file write even when CI runs with elevated permissions.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export XDG_DATA_HOME="$tmp/data" XDG_CONFIG_HOME="$tmp/config" XDG_CACHE_HOME="$tmp/cache"
game=(timeout 90 "${GODOT:-godot}" --path godot --audio-driver Dummy --rendering-driver opengl3 -- --rom "$PWD/build/emerald.gba")
render=("${game[@]}" --render-maps "$tmp/maps" --views game --maps LITTLEROOT_TOWN)
expect_failure() {
    local message=$1 status=0
    shift
    "$@" >"$tmp/log" 2>&1 || status=$?
    if [[ $status != 1 ]] || ! grep -Fq "$message" "$tmp/log"; then
        cat "$tmp/log"
        echo "expected exit 1 and '$message', got $status" >&2
        exit 1
    fi
}
"${render[@]}"
png=("$tmp/maps/"*.png)
json=("$tmp/maps/"*.json)
test -s "$png"
test -s "$json"
mv "$png" "$tmp/original.png"
mkdir "$png"
expect_failure "can't write $png" "${render[@]}"
rmdir "$png"
mv "$json" "$tmp/original.json"
mkdir "$json"
expect_failure "can't write $json" "${render[@]}"
expect_failure "can't write $tmp/maps" "${game[@]}" --frames 3 --screenshot "$tmp/maps"
echo "Renderer reports failed PNG, JSON and screenshot writes"
