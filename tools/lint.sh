#!/usr/bin/env bash
# The fast checks that need no ROM and no build: `make lint`, the pre-push hook and the CI
# lint job run this.
#
#   tools/lint.sh [BASE]     # BASE: the commit to compare with (default: where HEAD left origin/main)
#
#   1. tools/check_rules.py: the AGENTS.md rules a script can check
#   2. ruff check and ruff format --check: the Python in tools/ and .github/ (ruff.toml)
#   3. clang-format: the C and C++ files changed since BASE (.clang-format)
#   4. clang-tidy: the bridge's .cpp files changed since BASE (.clang-tidy)
#
# The tree is formatted (.git-blame-ignore-revs), so clang-format and clang-tidy look only at
# the files that changed, which keeps this fast.
# To fix formatting: clang-format -i FILES; ruff format.
set -uo pipefail
cd "$(dirname "$0")/.."

base="${1:-$(git merge-base HEAD origin/main 2>/dev/null || git rev-parse HEAD)}"
CLANG_VERSION=18
failed=()

step() { printf '\n== lint: %s\n' "$*"; }
tool() {   # name: the versioned binary when there is one
    if command -v "$1-$CLANG_VERSION" >/dev/null; then echo "$1-$CLANG_VERSION"
    elif command -v "$1" >/dev/null; then echo "$1"
    fi
}

step "AGENTS.md rules"
python3 -I tools/check_rules.py || failed+=("rules")

step "ruff (Python)"
if command -v ruff >/dev/null; then
    ruff check --quiet . && echo "ruff: clean" || failed+=("ruff: fix what it lists; many fixes are automatic with ruff check --fix")
    ruff format --check --quiet . && echo "ruff format: clean" || failed+=("ruff format: run  ruff format  on the files it lists")
else
    echo "ruff is not installed: run tools/setup_cloud.sh, or pipx install ruff==\$(sed -n 's/^RUFF_VERSION=//p' tools/setup_cloud.sh)"
    failed+=("ruff missing")
fi

# The C and C++ files changed since base, committed or not (deleted ones left out).
changed=$(git diff --name-only --diff-filter=d "$base" -- 'native/src' 'native/tests' 'client/src' 'client/tests' 'host' \
          | grep -E '\.(c|h|cpp|hpp)$' || true)

step "clang-format (files changed since ${base:0:10})"
cf="$(tool clang-format)"
if [ -z "$cf" ]; then
    echo "clang-format is not installed (apt install clang-format-$CLANG_VERSION)"; failed+=("clang-format missing")
elif [ -z "$changed" ]; then
    echo "clang-format: no C or C++ changes"
else
    $cf --version | grep -q "version $CLANG_VERSION\." || echo "warning: $cf is not version $CLANG_VERSION, which CI uses; its output can differ"
    # shellcheck disable=SC2086
    unformatted="$($cf --dry-run $changed 2>&1 | sed -nE 's/^([^:]+):[0-9]+:[0-9]+: (warning|error): code should be clang-formatted.*/\1/p' | sort -u)"
    if [ -n "$unformatted" ]; then
        echo "not formatted: $unformatted"
        # shellcheck disable=SC2086
        failed+=("clang-format: run  $cf -i $(echo $unformatted)")
    else
        echo "clang-format: clean"
    fi
fi

step "clang-tidy (bridge files changed since ${base:0:10})"
ct="$(tool clang-tidy)"
# a changed header is checked through the .cpp of the same name
tidy_files=$(for f in $changed; do
    case "$f" in native/*.hpp) f="${f%.hpp}.cpp" ;; esac
    case "$f" in native/*.cpp) [ -f "$f" ] && echo "$f" ;; esac
done | sort -u)
if [ -z "$ct" ]; then
    echo "clang-tidy is not installed (apt install clang-tidy-$CLANG_VERSION)"; failed+=("clang-tidy missing")
elif [ -z "$tidy_files" ]; then
    echo "clang-tidy: no bridge changes"
else
    # a configure-only build folder, for compile_commands.json (no compiling)
    if [ ! -f build/tidy/compile_commands.json ]; then
        cmake -S native -B build/tidy -G Ninja -DCMAKE_EXPORT_COMPILE_COMMANDS=ON >/dev/null || failed+=("clang-tidy: cmake configure failed")
    fi
    rct="$(tool run-clang-tidy)"
    if [ -n "$rct" ]; then
        # shellcheck disable=SC2086
        $rct -quiet -clang-tidy-binary "$(command -v "$ct")" -p build/tidy $(printf '%s$ ' $tidy_files) 2>/dev/null \
            | grep -vE '^(clang-tidy|[0-9]+ warnings? (and [0-9]+ errors? )?generated|Suppressed|Use -header-filter|Running clang-tidy)' \
            | tee /tmp/gba3d-tidy.$$ >/dev/null
    else
        # shellcheck disable=SC2086
        $ct -p build/tidy --quiet $tidy_files 2>/dev/null | tee /tmp/gba3d-tidy.$$ >/dev/null
    fi
    if grep -qE "(warning|error): " /tmp/gba3d-tidy.$$; then
        cat /tmp/gba3d-tidy.$$
        failed+=("clang-tidy: fix the findings above (.clang-tidy says why each check is on)")
    else
        echo "clang-tidy: clean ($(echo "$tidy_files" | wc -l) file(s))"
    fi
    rm -f /tmp/gba3d-tidy.$$
fi

echo
if [ ${#failed[@]} -gt 0 ]; then
    echo "lint failed:"
    printf '  - %s\n' "${failed[@]}"
    exit 1
fi
echo "lint: all clean"
