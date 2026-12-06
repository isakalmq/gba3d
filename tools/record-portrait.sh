#!/usr/bin/env bash
# Record the portrait layout with Godot's Movie Maker (--write-movie).
#
# Movie Maker takes its size from the project's window settings and ignores --resolution and
# runtime resizes, so this writes a temporary godot/override.cfg with the portrait size
# (540x720 by default: the view and the GBA screen at 3:2 each), runs the client, and removes it.
#
#   tools/record-portrait.sh OUT.avi [--frames N] [client args...]
#   tools/record-portrait.sh out.avi --rom emerald.gba --save emerald.sav --3d --no-minimap
#
# Env: GODOT (default godot), FPS (default 60), WIDTH (default 540), QUIT_AFTER (frames; default: until you close it)
set -euo pipefail
[ $# -ge 1 ] || { sed -n '2,12p' "$0"; exit 1; }
out=$(realpath -m "$1"); shift
here=$(cd "$(dirname "$0")/.." && pwd)
w=${WIDTH:-540}; h=$((w * 4 / 3))   # two 3:2 halves stacked: height = 4/3 of the width
cfg="$here/godot/override.cfg"
trap 'rm -f "$cfg"' EXIT
printf '[display]\nwindow/size/viewport_width=%d\nwindow/size/viewport_height=%d\n' "$w" "$h" > "$cfg"
quit=(); [ -z "${QUIT_AFTER:-}" ] || quit=(--quit-after "$QUIT_AFTER")
"${GODOT:-godot}" --path "$here/godot" --write-movie "$out" --fixed-fps "${FPS:-60}" "${quit[@]}" -- --portrait "$@"
