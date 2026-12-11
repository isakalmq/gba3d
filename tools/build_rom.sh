#!/usr/bin/env bash
# Builds Pokémon Emerald (US) from the pret decomp and checks it matches the retail ROM.
#
#   tools/build_rom.sh [OUT]          # default OUT: build/emerald.gba
#
# Needs git, gcc, make, libpng-dev and binutils-arm-none-eabi. The decomp and its compiler
# (agbcc) are cloned at pinned commits into build/rom-src (override with ROM_SRC=...), and
# reused on later runs. The ROM is never committed: build/ is ignored.
set -euo pipefail

POKEEMERALD_COMMIT=6794a61d4d2d1efdc5a8002bd0fd05ac2a06f516
AGBCC_COMMIT=da598c1d918402c42c0c0d7128ba14567f3175e9
EMERALD_SHA1=f3ae088181bf583e55daf962a92bb46f4f1d07b7

root="$(cd "$(dirname "$0")/.." && pwd)"
out="${1:-$root/build/emerald.gba}"
src="${ROM_SRC:-$root/build/rom-src}"

if [ -f "$out" ] && [ "$(sha1sum "$out" | cut -d' ' -f1)" = "$EMERALD_SHA1" ]; then
    echo "$out is already built"
    exit 0
fi

for tool in git gcc make arm-none-eabi-as libpng-config; do
    command -v "$tool" >/dev/null || { echo "missing $tool (apt install git build-essential libpng-dev binutils-arm-none-eabi)" >&2; exit 1; }
done

# Clone (or move) a repository to a pinned commit.
checkout() {   # url dir commit
    if [ ! -d "$2/.git" ]; then
        git init -q "$2"
        git -C "$2" remote add origin "$1"
    fi
    if [ "$(git -C "$2" rev-parse -q --verify HEAD || true)" != "$3" ]; then
        git -C "$2" fetch -q --depth 1 origin "$3"
        git -C "$2" checkout -q --force FETCH_HEAD
    fi
}

mkdir -p "$src"
checkout https://github.com/pret/agbcc.git "$src/agbcc" "$AGBCC_COMMIT"
checkout https://github.com/pret/pokeemerald.git "$src/pokeemerald" "$POKEEMERALD_COMMIT"

jobs="$(nproc 2>/dev/null || echo 2)"
if [ ! -x "$src/pokeemerald/tools/agbcc/bin/agbcc" ]; then
    echo "building agbcc..."
    (cd "$src/agbcc" && ./build.sh >build.log 2>&1 && ./install.sh ../pokeemerald >>build.log 2>&1) ||
        { tail -20 "$src/agbcc/build.log" >&2; exit 1; }
fi

echo "building pokeemerald..."
(cd "$src/pokeemerald" && make -j"$jobs" >build.log 2>&1) ||
    { tail -20 "$src/pokeemerald/build.log" >&2; exit 1; }

sum="$(sha1sum "$src/pokeemerald/pokeemerald.gba" | cut -d' ' -f1)"
if [ "$sum" != "$EMERALD_SHA1" ]; then
    echo "built ROM has SHA-1 $sum, expected $EMERALD_SHA1" >&2
    exit 1
fi
mkdir -p "$(dirname "$out")"
cp "$src/pokeemerald/pokeemerald.gba" "$out"
echo "$out"
