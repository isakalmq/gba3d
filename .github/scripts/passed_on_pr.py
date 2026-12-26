#!/usr/bin/env python3
"""Whether a commit's exact files already passed CI on a pull request.

    passed_on_pr.py SHA [--since SHA]       # writes passed= and skip_tests= to $GITHUB_OUTPUT

A PR's run tests the merge of the PR with its base. When it passes, its `passed` job uploads an
artifact named after that merge's git tree, passed-<tree>. Merging the PR gives main the same
tree, unless main moved in between, so main can go live without waiting for its own tests.

skip_tests: main doesn't run them at all, unless the push (--since: the commit before it) changed
C or C++. Those still run, without holding anything up: they fill the compiler caches that new
PRs start from. Needs `gh` with GH_TOKEN and GITHUB_REPOSITORY.
"""

import argparse
import json
import os
import subprocess

REPO = os.environ["GITHUB_REPOSITORY"]
CODE = (".c", ".h", ".cpp", ".hpp", ".cmake", "CMakeLists.txt", "godot_build_profile.json")


def api(path):
    return json.loads(subprocess.run(["gh", "api", path], check=True, capture_output=True).stdout)


def passed(sha):
    tree = api(f"repos/{REPO}/git/commits/{sha}")["tree"]["sha"]
    found = api(f"repos/{REPO}/actions/artifacts?name=passed-{tree}&per_page=100")["artifacts"]
    # a fork's PR runs its own workflow, so it could upload this without passing anything
    return any(
        not a["expired"] and a["workflow_run"]["head_repository_id"] == a["workflow_run"]["repository_id"]
        for a in found
    )


def changes_code(since, sha):
    files = api(f"repos/{REPO}/compare/{since}...{sha}")["files"]
    return len(files) >= 300 or any(f["filename"].endswith(CODE) for f in files)  # 300: the API lists no more


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sha")
    ap.add_argument("--since")
    args = ap.parse_args()
    ok = passed(args.sha)
    skip = ok and bool(args.since) and not changes_code(args.since, args.sha)
    result = f"passed={str(ok).lower()}\nskip_tests={str(skip).lower()}\n"
    print(result, end="")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(result)


if __name__ == "__main__":
    main()
