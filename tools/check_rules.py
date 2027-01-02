#!/usr/bin/env python3
"""Checks the AGENTS.md rules that a script can check, so a broken rule fails `make check`
and CI with a message that says what to do instead.

    tools/check_rules.py            # all rules; exit 1 on a failure
    tools/check_rules.py --list     # the rules and what each one checks

Each failure prints the file and line, the rule from AGENTS.md and the fix. A deliberate
exception goes in tools/check_rules_allow.txt (one `rule path  # why` per line), never in
the source, so every exception is its own reviewed change. Warnings (file size) print but
don't fail.

Add a rule when an AGENTS.md rule can be checked by reading files: a regex over the
sources, an include list, a comparison with a data file. Keep each one fast (the whole
script runs in well under a second) and give it a message an agent can act on alone.
"""

import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOW_FILE = ROOT / "tools/check_rules_allow.txt"

# The C and C++ that the web build compiles: no threads, no exceptions (docs/web.md).
WEB_SOURCES = ["native/src", "client/src", "host"]
CPP_SUFFIXES = {".c", ".h", ".cpp", ".hpp"}
# Views read the Presentation and the host's grid; they never touch the emulator.
VIEWS = ["client/src/map_view_2d", "client/src/world_view_3d"] + [
    f"client/src/world_{part}"
    for part in ("doors", "marks", "meshes", "models", "particles", "people", "props", "reflection", "rooms", "terrain")
]
VIEW_FORBIDDEN_INCLUDES = {"host.hpp", "memory.hpp", "gbahost.h", "gba_video.hpp"}
FILE_LINES_WARNING = 1000


@dataclass
class Finding:
    rule: str
    path: str
    line: int
    text: str


@dataclass
class Rule:
    name: str
    agents_md: str  # the rule as AGENTS.md states it
    fix: str  # what to do instead


RULES = {
    r.name: r
    for r in [
        Rule(
            "no-threads",
            "The web build has no threads: keep client/ and native/ free of threads and thread-local storage.",
            "Do the work on the game loop (spread it over frames if it is slow); don't start threads or use thread_local.",
        ),
        Rule(
            "no-exceptions",
            "The web build aborts on a throw: don't rely on catching C++ exceptions in client/ and native/.",
            "Return an error instead (std::optional, an error string, or a result struct; see "
            "native/src/decode.hpp and native/src/memory.hpp). Throwing on broken bundled data that "
            "should abort anyway needs an entry in tools/check_rules_allow.txt saying so.",
        ),
        Rule(
            "no-godot-in-bridge",
            "The bridge (native/) has no Godot dependency.",
            "Keep the logic in native/src with plain C++ types and do the Godot part in client/src.",
        ),
        Rule(
            "views-dont-touch-emulator",
            "Views (MapView2D, WorldView3D) never touch the emulator or keep game state; they read "
            "the Presentation's tracks and the host's grid.",
            "Read what the view needs from the snapshot, the grid or the Presentation. If the bridge "
            "doesn't offer it yet, add it to the bridge (native/src) and its snapshot, with a real-ROM test.",
        ),
        Rule(
            "no-behaviour-names",
            "What a metatile behaviour means is its class in native/data/tiles_<game>.json "
            "(emerald::Tiles): never match on a behaviour's name in code.",
            "Give the behaviour a class in native/data/tiles_<game>.json and test the class through emerald::Tiles.",
        ),
        Rule(
            "build-profile",
            "After including a new godot_cpp/classes/*.hpp, run tools/gen_godot_build_profile.py.",
            "Run tools/gen_godot_build_profile.py (after `make client` has fetched godot-cpp) and commit "
            "client/godot_build_profile.json.",
        ),
        Rule(
            "file-size",
            f"(warning) Source files past {FILE_LINES_WARNING} lines are hard to work on and conflict between threads.",
            "Put new work in a new file next to it rather than growing this one.",
        ),
    ]
}


def rel(p: Path) -> str:
    return p.relative_to(ROOT).as_posix()


def sources(dirs, suffixes=CPP_SUFFIXES):
    for d in dirs:
        for p in sorted((ROOT / d).rglob("*")):
            if p.is_file() and p.suffix in suffixes:
                yield p


def strip_comments_and_strings(line: str, in_block: bool) -> tuple[str, bool]:
    """The code on a line, without comments or string contents (so a comment that mentions
    `throw` doesn't count). Tracks /* */ across lines; good enough for our sources."""
    out = []
    i = 0
    while i < len(line):
        if in_block:
            end = line.find("*/", i)
            if end < 0:
                return "".join(out), True
            i, in_block = end + 2, False
        elif line.startswith("//", i):
            break
        elif line.startswith("/*", i):
            in_block = True
            i += 2
        elif line[i] in "\"'":
            q = line[i]
            j = i + 1
            while j < len(line) and line[j] != q:
                j += 2 if line[j] == "\\" else 1
            out.append(q + q)
            i = j + 1
        else:
            out.append(line[i])
            i += 1
    return "".join(out), in_block


def code_lines(path: Path):
    in_block = False
    for n, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        code, in_block = strip_comments_and_strings(raw, in_block)
        yield n, raw, code


def grep_code(rule, dirs, pattern):
    rx = re.compile(pattern)
    for p in sources(dirs):
        for n, raw, code in code_lines(p):
            if rx.search(code):
                yield Finding(rule, rel(p), n, raw.strip())


def check_threads():
    yield from grep_code(
        "no-threads",
        WEB_SOURCES,
        r"\bstd::(thread|jthread|mutex|recursive_mutex|shared_mutex|async|condition_variable)\b"
        r"|\bthread_local\b|\bpthread_\w+|<thread>|<mutex>|<future>",
    )


def check_exceptions():
    yield from grep_code("no-exceptions", ["native/src", "client/src"], r"\b(throw|try|catch)\b")


def check_godot_in_bridge():
    rx = re.compile(r'#\s*include\s*[<"](godot|gdextension)')
    for p in sources(["native"]):
        if "third_party" in p.parts:
            continue
        for n, raw, _ in code_lines(p):
            if rx.search(raw):
                yield Finding("no-godot-in-bridge", rel(p), n, raw.strip())


def check_views():
    inc = re.compile(r'#\s*include\s*"([^"]+)"')
    # the host's grid (grid(), grid_version()) is the views' to read; anything else on the host is
    # the emulator
    host_call = re.compile(r"\bhost\s*\(\s*\)\s*(\.|->)\s*(?!grid\w*\s*\()\w+")
    for stem in VIEWS:
        for p in (ROOT / (stem + ".hpp"), ROOT / (stem + ".cpp")):
            if not p.exists():
                continue
            for n, raw, code in code_lines(p):
                m = inc.search(raw)
                if m and Path(m.group(1)).name in VIEW_FORBIDDEN_INCLUDES:
                    yield Finding("views-dont-touch-emulator", rel(p), n, raw.strip())
                elif host_call.search(code):
                    yield Finding("views-dont-touch-emulator", rel(p), n, raw.strip())


def check_behaviour_names():
    # Behaviour names live in the data files; code that spells one is matching on a name.
    rx = re.compile(r'"MB_[A-Z0-9_]+"')
    for p in sources(["native/src", "client/src"]):
        for n, raw, _ in code_lines(p):
            # look at the raw line: the names are in strings, which code_lines empties
            if rx.search(raw.split("//")[0]):
                yield Finding("no-behaviour-names", rel(p), n, raw.strip())


def godot_header_name(cls: str) -> str:
    """godot-cpp's header name for a class (a copy of binding_generator.camel_to_snake)."""
    name = re.sub("(.)([A-Z][a-z]+)", r"\1_\2", cls)
    name = re.sub("([a-z0-9])([A-Z])", r"\1_\2", name)
    return name.replace("2_D", "2D").replace("3_D", "3D").lower()


def check_build_profile():
    profile = ROOT / "client/godot_build_profile.json"
    enabled = json.loads(profile.read_text())["enabled_classes"]
    headers = {godot_header_name(c) for c in enabled}
    rx = re.compile(r"godot_cpp/classes/([a-z0-9_]+)\.hpp")
    for p in sources(["client/src"]):
        for n, raw, _ in code_lines(p):
            m = rx.search(raw)
            if m and m.group(1) not in headers:
                yield Finding("build-profile", rel(p), n, raw.strip())


def check_file_size():
    for p in sources(["native/src", "native/tests", "client/src", "client/tests", "host"]):
        n = sum(1 for _ in p.open(encoding="utf-8", errors="replace"))
        if n > FILE_LINES_WARNING:
            yield Finding("file-size", rel(p), n, f"{n} lines")


CHECKS = [
    check_threads,
    check_exceptions,
    check_godot_in_bridge,
    check_views,
    check_behaviour_names,
    check_build_profile,
    check_file_size,
]
WARNINGS = {"file-size"}


def load_allow():
    allow = set()
    if ALLOW_FILE.exists():
        for n, line in enumerate(ALLOW_FILE.read_text().splitlines(), 1):
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) != 2 or parts[0] not in RULES:
                sys.exit(f"{rel(ALLOW_FILE)}:{n}: expected `rule path  # why`, with a rule from --list")
            allow.add((parts[0], parts[1]))
    return allow


def main():
    if "--list" in sys.argv:
        for r in RULES.values():
            print(f"{r.name}\n  rule: {r.agents_md}\n  fix:  {r.fix}\n")
        return 0
    allow = load_allow()
    used = set()
    errors, warnings = [], []
    for check in CHECKS:
        for f in check():
            if (f.rule, f.path) in allow:
                used.add((f.rule, f.path))
                continue
            (warnings if f.rule in WARNINGS else errors).append(f)
    for rule, path in sorted(allow - used):
        errors.append(Finding("stale-allow", rel(ALLOW_FILE), 0, f"{rule} {path}"))

    for f in warnings:
        print(f"warning: {f.path}: {f.text} [{f.rule}]: {RULES[f.rule].fix}")
    by_rule = {}
    for f in errors:
        by_rule.setdefault(f.rule, []).append(f)
    for rule, found in by_rule.items():
        print()
        for f in found:
            print(f"{f.path}:{f.line}: {f.text}")
        if rule == "stale-allow":
            print("  These exceptions no longer match anything: delete them from tools/check_rules_allow.txt.")
        else:
            print(f"  [{rule}] {RULES[rule].agents_md}")
            print(f"  Fix: {RULES[rule].fix}")
    if errors:
        print(
            f"\ncheck_rules: {len(errors)} problem(s). The rules are in AGENTS.md; `tools/check_rules.py --list` explains each."
        )
        return 1
    print(f"check_rules: all {len(RULES)} rules pass" + (f" ({len(warnings)} warning(s))" if warnings else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
