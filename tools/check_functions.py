#!/usr/bin/env python3
"""Keeps functions small: fails on one that is too long, branches too much or takes too many
parameters (`make lint`, CI; measured by lizard).

    tools/check_functions.py            # exit 1 on a function past a limit
    tools/check_functions.py --update   # after making one smaller: lowers its line in the list

The functions that were past a limit when the check was added are in tools/function_limits.txt,
each with its size then. They may only shrink: a listed function that grows fails, and so does a
line that is higher than it needs to be. --update never raises a number or adds a function.
The Blender model scripts (tools/blender) and the tests aren't measured.
"""

import csv
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent.parent
LIST = ROOT / "tools/function_limits.txt"
SOURCES = ["native/src", "native/tools", "client/src", "host", "tools"]


class Size(NamedTuple):
    lines: int  # of code: no comments or blank lines
    branches: int  # paths through it (cyclomatic complexity)
    parameters: int

    def within(self, other: "Size") -> bool:
        return all(a <= b for a, b in zip(self, other))


LIMITS = Size(lines=80, branches=15, parameters=7)
HEADER = f"""# Functions past the limits of tools/check_functions.py ({LIMITS.lines} lines, {LIMITS.branches} branches, {LIMITS.parameters} parameters) when it was
# added: file, function, lines, branches, parameters. They may only shrink; after making one
# smaller, run  tools/check_functions.py --update
"""


def measure() -> dict[tuple[str, str], Size]:
    """Every function past a limit. Overloads share a name: the largest of each number counts."""
    cmd = ["lizard", "-l", "cpp", "-l", "python", "--csv", "-x", "*/blender/*", "-x", "*/test_*", *SOURCES]
    done = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if not done.stdout:
        sys.exit(f"check_functions: lizard failed:\n{done.stderr}")
    found: dict[tuple[str, str], Size] = {}
    for lines, branches, _, parameters, _, _, path, name, *_ in csv.reader(done.stdout.splitlines()):
        size = Size(int(lines), int(branches), int(parameters))
        if not size.within(LIMITS):
            key = (path, name)
            found[key] = Size(*map(max, size, found.get(key, size)))
    return found


def load() -> dict[tuple[str, str], Size]:
    listed = {}
    for line in LIST.read_text().splitlines():
        if line and not line.startswith("#"):
            path, name, *numbers = line.split()
            listed[path, name] = Size(*map(int, numbers))
    return listed


def save(listed: dict[tuple[str, str], Size]) -> None:
    rows = [f"{path} {name} {' '.join(map(str, size))}\n" for (path, name), size in sorted(listed.items())]
    LIST.write_text(HEADER + "".join(rows))


def main() -> int:
    found, listed = measure(), load()
    if "--update" in sys.argv:
        listed = {k: Size(*map(min, size, found[k])) for k, size in listed.items() if k in found}
        save(listed)
    problems = [
        f"{path}: {name} has {size.lines} lines, {size.branches} branches, {size.parameters} parameters"
        + (f" (was {' / '.join(map(str, listed[path, name]))})" if (path, name) in listed else "")
        for (path, name), size in sorted(found.items())
        if not size.within(listed.get((path, name), LIMITS))
    ]
    for p in problems:
        print(p)
    if problems:
        print(
            f"  The limits are {LIMITS.lines} lines, {LIMITS.branches} branches and {LIMITS.parameters} parameters. "
            "Split the function into steps with names,\n  put cases in a table or a std::variant, or group "
            "parameters in a struct. Don't add it to tools/function_limits.txt."
        )
        return 1
    stale = [f"{path} {name}" for (path, name), size in sorted(listed.items()) if found.get((path, name)) != size]
    if stale:
        print("\n".join(stale) + "\n  These got smaller: run  tools/check_functions.py --update")
        return 1
    print(f"check_functions: clean ({len(listed)} older functions still past the limits)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
