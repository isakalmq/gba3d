#!/usr/bin/env bash
# Run after the desktop client and godot --import. Exercise the exported launcher
# with the regular Godot binary and an isolated user://, including across restarts.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export XDG_DATA_HOME="$tmp/data" XDG_CONFIG_HOME="$tmp/config" XDG_CACHE_HOME="$tmp/cache"
sed '/^config_version=/a _custom_features="template"' godot/project.godot >"$tmp/project.godot"
ln -s "$PWD"/godot/{assets,bin,Main.tscn,gba3d.gdextension} "$tmp/"
mkdir "$tmp/.godot"
ln -s "$PWD"/godot/.godot/{extension_list.cfg,imported} "$tmp/.godot/"
for step in retry reopen recover; do
    timeout 60 "${GODOT:-godot}" --headless --path "$tmp" --script "$PWD/tools/test_launcher.gd" -- \
        "$step" "$PWD/build/emerald.gba" "$PWD/native/tests/saves/emerald_finished.sav"
done
