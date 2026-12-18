#!/usr/bin/env python3
"""Fails when a file that is about to be published holds a Pokémon ROM.

    tools/check_no_rom.py PATH...      # files or folders (searched recursively)

The ROM is built from the decomp for the tests and must never be shipped (README, AGENTS.md).
CI runs this on everything it uploads: the web build, the desktop build and the release
archives. A file fails when it is a known ROM (by SHA-1), or when it contains a GBA cartridge
header of a game in native/data (title and game code, as at 0xA0 in the ROM), which any copy
of the ROM, raw or stored inside a .pck or a zip, carries. Zips are searched member by member.
"""

import hashlib
import io
import sys
import zipfile
from pathlib import Path

# SHA-1 of every ROM the project builds or supports (tools/build_rom.sh).
ROM_SHA1 = {"f3ae088181bf583e55daf962a92bb46f4f1d07b7"}  # Pokémon Emerald (US)
# Cartridge title (12 bytes) followed by the game code (4 bytes), as at 0xA0.
HEADERS = [b"POKEMON EMERBPEE"]


def problems(name, data):
    if hashlib.sha1(data).hexdigest() in ROM_SHA1:
        yield f"{name} is a ROM"
    for header in HEADERS:
        if header in data:
            yield f"{name} contains a ROM header ({header.decode()})"
    if data[:4] == b"PK\x03\x04":
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for member in z.namelist():
                    yield from problems(f"{name}!{member}", z.read(member))
        except zipfile.BadZipFile:
            pass


def main(paths):
    if not paths:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    found, checked = [], 0
    for root in map(Path, paths):
        files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
        if not root.exists():
            found.append(f"{root} does not exist")
        for f in files:
            checked += 1
            found.extend(problems(str(f), f.read_bytes()))
    for line in found:
        print(f"check_no_rom: {line}", file=sys.stderr)
    if not found:
        print(f"check_no_rom: {checked} files, no ROM")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
