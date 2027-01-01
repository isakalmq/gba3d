#!/usr/bin/env bash
# The fast checks that need no ROM and no build: `make lint`, the pre-push hook and the CI
# lint job run this.
#
#   tools/lint.sh [BASE]     # BASE: the commit to compare with (default: where HEAD left origin/main)
#
#   1. tools/check_rules.py: the AGENTS.md rules a script can check
#   2. tools/check_functions.py: no function too long or with too many branches (lizard)
#   3. ruff check and ruff format --check: the Python in tools/ and .github/ (ruff.toml)
#   4. clang-format: the C and C++ files changed since BASE (.clang-format)
#   5. clang-tidy: the bridge's .cpp files changed since BASE (.clang-tidy)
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

step "function sizes"
if command -v lizard >/dev/null; then
    python3 -I tools/check_functions.py || failed+=("function sizes: see above")
else
    echo "lizard is not installed: run tools/setup_cloud.sh, or pipx install lizard==\$(sed -n 's/^LIZARD_VERSION=//p' tools/setup_cloud.sh)"
    failed+=("lizard missing")
fi

step "ruff (Python)"
if command -v ruff >/dev/null; then
    ruff check --quiet . && echo "ruff: clean" || failed+=("ruff: fix what it lists; many fixes are automatic with ruff check --fix")
    ruff format --check --quiet . && echo "ruff format: clean" || failed+=("ruff format: run  ruff format  on the files it lists")
else
    echo "ruff is not installed: run tools/setup_cloud.sh, or pipx install ruff==\$(sed -n 's/^RUFF_VERSION=//p' tools/setup_cloud.sh)"
    failed+=("ruff missing")
fi

# The C and C++ files changed since base, committed or not (deleted ones left out).
tmp=$(mktemp -d) || exit 1
trap 'rm -rf "$tmp"' EXIT
if ! git diff --name-only -z --diff-filter=d "$base" -- native/src native/tests client/src client/tests host >"$tmp/files"; then
    echo "lint: could not compare against $base" >&2
    exit 1
fi
changed=()
tidy_files=()
while IFS= read -r -d '' f; do
    case "$f" in *.c|*.h|*.cpp|*.hpp) changed+=("$f") ;; esac
    # Check a changed header through the .cpp of the same name.
    case "$f" in native/*.hpp) f="${f%.hpp}.cpp" ;; esac
    case "$f" in native/*.cpp) [ -f "$f" ] && tidy_files+=("$f") ;; esac
done <"$tmp/files"

step "clang-format (files changed since ${base:0:10})"
cf="$(tool clang-format)"
if [ -z "$cf" ]; then
    echo "clang-format is not installed (apt install clang-format-$CLANG_VERSION)"; failed+=("clang-format missing")
elif [ ${#changed[@]} -eq 0 ]; then
    echo "clang-format: no C or C++ changes"
elif "$cf" --dry-run --Werror "${changed[@]}"; then
    echo "clang-format: clean"
else
    failed+=("clang-format: check the diagnostics above; run $cf -i on unformatted files")
fi

step "clang-tidy (bridge files changed since ${base:0:10})"
ct="$(tool clang-tidy)"
if [ -z "$ct" ]; then
    echo "clang-tidy is not installed (apt install clang-tidy-$CLANG_VERSION)"; failed+=("clang-tidy missing")
elif [ ${#tidy_files[@]} -eq 0 ]; then
    echo "clang-tidy: no bridge changes"
elif ! cmake -S native -B build/tidy -G Ninja -DCMAKE_EXPORT_COMPILE_COMMANDS=ON >"$tmp/config" 2>&1 ||
     [ ! -s build/tidy/compile_commands.json ]; then
    cat "$tmp/config"
    failed+=("clang-tidy: could not generate build/tidy/compile_commands.json")
else
    # Pass exact paths, including spaces, and retain stderr and exit status on tool failures.
    # .clang-tidy promotes findings to errors. Also catch diagnostics that exit successfully.
    if ! printf '%s\0' "${tidy_files[@]}" | sort -zu |
         xargs -0 -P "${JOBS:-2}" -n 1 "$ct" -p build/tidy --quiet >"$tmp/tidy" 2>&1 ||
         grep -qE '(warning|error): ' "$tmp/tidy"; then
        cat "$tmp/tidy"
        failed+=("clang-tidy: check the diagnostics above")
    else
        echo "clang-tidy: clean"
    fi
fi

echo
if [ ${#failed[@]} -gt 0 ]; then
    echo "lint failed:"
    printf '  - %s\n' "${failed[@]}"
    exit 1
fi
echo "lint: all clean"
