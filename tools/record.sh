#!/usr/bin/env bash
# Records a vertical (3:4) video of the game: the 3D view stacked above the GBA screen.
#
#   tools/record.sh [OUT.mp4] [client options...]
#
#   tools/record.sh                                    # recordings/gba3d-DATE.mp4, build/emerald.gba
#   tools/record.sh clip.mp4 --save emerald.sav        # play from a save
#   tools/record.sh clip.mp4 --state x.ss1 --frames 600 --intents "hold:right,40"   # scripted
#
# Play as usual and close the window to stop; the video is then converted to MP4 (H.264).
# Client options are the usual ones (docs/godot-client.md); the client starts in the portrait
# layout and the 3D view (F3/F4 still switch while recording), and --rom defaults to
# build/emerald.gba.
# Paths may be relative to where you run this from.
#
# It uses Godot's Movie Maker: every frame is rendered and saved at a steady 60 fps, so the
# video is smooth even when the game runs slower than real time while recording. The movie
# size comes from the "movie" overrides in godot/project.godot (1080x1440, shown in a 540x720
# window). The game's sound is recorded with it (Movie Maker mixes it frame by frame, in step
# with the picture); pass --mute for a silent track.
#
# Needs Godot (GODOT=..., default godot), ffmpeg, and a built client (make client godot).
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
read -ra godot <<< "${GODOT:-godot}"   # may carry options, e.g. GODOT="godot --rendering-driver opengl3"

out=""
if [ $# -gt 0 ] && [[ "$1" != --* ]]; then out="$1"; shift; fi
if [ -z "$out" ]; then
    mkdir -p "$root/recordings"
    out="$root/recordings/gba3d-$(date +%Y%m%d-%H%M%S).mp4"
fi
out="$(realpath -m "$out")"

# Godot runs from godot/, so make the file paths absolute.
args=() has_rom=""
while [ $# -gt 0 ]; do
    case "$1" in
        --rom|--save|--state|--screenshot)
            [ $# -ge 2 ] || { echo "$1 needs a path" >&2; exit 1; }
            [ "$1" = --rom ] && has_rom=1
            args+=("$1" "$(realpath -m "$2")"); shift 2 ;;
        *) args+=("$1"); shift ;;
    esac
done
[ -n "$has_rom" ] || args+=(--rom "$root/build/emerald.gba")

command -v "${godot[0]}" >/dev/null || { echo "Godot not found (set GODOT=/path/to/godot)" >&2; exit 1; }
command -v ffmpeg >/dev/null || { echo "ffmpeg not found" >&2; exit 1; }

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

echo "Recording; close the window to stop."
"${godot[@]}" --path "$root/godot" --write-movie "$tmp/movie.avi" --fixed-fps 60 -- \
    "${args[@]}" || echo "Godot exited with status $?; converting what was recorded"
[ -s "$tmp/movie.avi" ] || { echo "nothing was recorded" >&2; exit 1; }

mkdir -p "$(dirname "$out")"
ffmpeg -loglevel error -stats -y -i "$tmp/movie.avi" \
    -c:a aac -b:a 160k -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -movflags +faststart "$out"
echo "Saved $out"
