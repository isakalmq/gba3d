#!/bin/sh
# Rebuild interior pieces and every variant of each (kit.variant):
#
#   tools/blender/interior/build.sh                     # all pieces
#   tools/blender/interior/build.sh bed desk            # just these scripts
#
# writes godot/assets/interior/<variant>.glb; then run `make godot` to import them.
set -e
cd "$(dirname "$0")/../../.."
BLENDER=${BLENDER:-blender}
if [ $# -eq 0 ]; then set -- tools/blender/interior/pieces/*.py; fi
for p in "$@"; do
    case $p in *.py) ;; *) p=tools/blender/interior/pieces/$p.py ;; esac
    # a script with variants lists them; one without builds itself straight away
    out=$("$BLENDER" -b --factory-startup -P "$p" -- --variant list 2>&1)
    vs=$(printf '%s\n' "$out" | sed -n 's/^variants: //p')
    if [ -z "$vs" ]; then printf '%s\n' "$out" | grep '^exported' || true; continue; fi
    for v in $vs; do
        "$BLENDER" -b --factory-startup -P "$p" -- --variant "$v" 2>&1 | grep '^exported'
    done
done
