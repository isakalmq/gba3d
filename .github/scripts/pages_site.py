#!/usr/bin/env python3
"""Assembles the GitHub Pages site: main's web build at the root, each open PR's at pr-N/.

    pages_site.py OUT [--main-build DIR] [--pr N [--pr-build DIR] [--pr-renders DIR]] [--viewer DIR]
                       [--maps DIR]

Pages (with "GitHub Actions" as its source) replaces the whole site on every deploy, so each
deploy puts it together again from the builds the CI runs keep as artifacts:

- the root: `gba3d-web` from the newest push run on main that passed, or whose files had passed
  on their PR (passed_on_pr.py: such a run goes live before it ends), or DIR when this run is
  main's (it may go live, or it wouldn't deploy);
- pr-N/: `gba3d-web-preview` from the newest run on each open PR's branch (PRs from forks
  have no previews), or DIR for the PR whose run this is (its artifact is in this run);
- pr-N/renders/: the PR's before and after pictures of the 3D view, `gba3d-renders` from the
  newest run on its branch that made them (tools/render_diff.py), or --pr-renders for this run.
  A PR's run first deploys without its own, which take longer, so until then the last ones stay;
- viewer/ and pr-N/viewer/: the model viewer (tools/modelviewer), `gba3d-viewer` from main's run
  and from the newest run on each PR's branch that made one (only PRs that change what it shows
  do), or --viewer for this run's;
- viewer/maps/ and pr-N/viewer/maps/: its map tool (tools/mapviewer/published.py), `gba3d-maps`
  from the newest run on main and on each PR's branch that made one, or --maps for this run's.
  Like the renders it takes longer, so a run first deploys with the last one.

A Pages site may hold 1 GB, and a build is about 100 MB, so the most recently updated PRs
come first and the rest are left out; a PR that doesn't fit loses its map tool first. Writes `previews` and `left_out` (space-separated PR
numbers) to $GITHUB_OUTPUT. Needs `gh` with GH_TOKEN and GITHUB_REPOSITORY.
"""

import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from passed_on_pr import passed  # noqa: E402

BUDGET = 900 * 1024 * 1024  # leaves room under the 1 GB limit
REPO = os.environ["GITHUB_REPOSITORY"]


def api(path):
    return json.loads(subprocess.run(["gh", "api", path], check=True, capture_output=True).stdout)


def api_bytes(path):
    return subprocess.run(["gh", "api", path], check=True, capture_output=True).stdout


def artifacts(name):
    """Unexpired artifacts with this name, newest first."""
    out, page = [], 1
    while True:
        got = api(f"repos/{REPO}/actions/artifacts?name={name}&per_page=100&page={page}")["artifacts"]
        out += [a for a in got if not a["expired"]]
        if len(got) < 100:
            break
        page += 1
    return sorted(out, key=lambda a: a["created_at"], reverse=True)


def unpack(artifact, dest):
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(api_bytes(f"repos/{REPO}/actions/artifacts/{artifact['id']}/zip"))) as z:
        z.extractall(dest)


def put(found, wanted, dest):
    """Unpacks the newest of these artifacts whose workflow run is `wanted`, when there is one."""
    a = next((a for a in found if wanted(a["workflow_run"])), None)
    if a:
        unpack(a, dest)


def put_viewer(tools, mine, branch, wanted, dest):
    """Puts the model viewer and its map tool in `dest`: this run's own (`mine`, each may be missing)
    or from `tools`, the artifacts of each. The maps, which use the viewer's files, only with it."""
    (viewers, maps), (viewer, its_maps) = tools, mine
    if viewer:
        shutil.copytree(viewer, dest)
    else:
        put(viewers, wanted, dest)
    if not (dest / "index.html").exists():
        return
    if its_maps:
        shutil.copytree(its_maps, dest / "maps")
    else:
        put(maps, lambda run: run.get("head_branch") == branch, dest / "maps")


def size(path):
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--main-build", type=Path)
    ap.add_argument("--pr", type=int)
    ap.add_argument("--pr-build", type=Path)
    ap.add_argument("--pr-renders", type=Path)
    ap.add_argument("--viewer", type=Path)
    ap.add_argument("--maps", type=Path)
    args = ap.parse_args()
    out = args.out
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)

    tools = artifacts("gba3d-viewer"), artifacts("gba3d-maps")

    # main: the newest build whose run passed (the one main deployed)
    if args.main_build:
        shutil.copytree(args.main_build, out, dirs_exist_ok=True)
        put_viewer(tools, (args.viewer, args.maps), "main", lambda run: False, out / "viewer")
        print("main: this run")
    for a in [] if args.main_build else artifacts("gba3d-web"):
        run = a["workflow_run"]
        if run.get("head_branch") != "main":
            continue
        if api(f"repos/{REPO}/actions/runs/{run['id']}")["conclusion"] == "success" or passed(run["head_sha"]):
            print(f"main: run {run['id']} ({run['head_sha'][:7]})")
            unpack(a, out)
            put_viewer(tools, (None, None), "main", lambda v, run=run: v["id"] == run["id"], out / "viewer")
            break
    else:
        if not args.main_build:
            sys.exit(
                "pages_site: no build of main to put at the root (has a push run on main passed in the last 90 days?)"
            )
    used = size(out)

    previews = artifacts("gba3d-web-preview")
    renders = artifacts("gba3d-renders")
    prs = [
        p
        for p in api(f"repos/{REPO}/pulls?state=open&per_page=100")
        if p["head"]["repo"] and p["head"]["repo"]["full_name"] == REPO
    ]
    prs.sort(key=lambda p: p["updated_at"], reverse=True)
    if args.pr and not any(p["number"] == args.pr for p in prs):
        prs.insert(0, {"number": args.pr, "head": {"ref": None}})

    def add(pr):
        """Puts the PR's preview and renders in the site; whether it has a preview."""
        n, branch = pr["number"], pr["head"]["ref"]
        dest = out / f"pr-{n}"
        if n == args.pr and args.pr_build:
            shutil.copytree(args.pr_build, dest)
        else:
            a = next((a for a in previews if a["workflow_run"].get("head_branch") == branch), None)
            if not a:
                return False
            unpack(a, dest)
        if n == args.pr and args.pr_renders:
            shutil.copytree(args.pr_renders, dest / "renders")
        else:
            put(renders, lambda r: r.get("head_branch") == branch, dest / "renders")
        mine = (args.viewer, args.maps) if n == args.pr else (None, None)
        put_viewer(tools, mine, branch, lambda run: run.get("head_branch") == branch, dest / "viewer")
        return True

    # a build takes several seconds to download and unpack: a few at once
    with ThreadPoolExecutor(6) as pool:
        added = list(pool.map(add, prs))
    shown, left_out = [], []
    for pr, has_preview in zip(prs, added):
        n = pr["number"]
        dest = out / f"pr-{n}"
        if not has_preview:
            print(f"pr-{n}: no preview build")
            continue
        if used + size(dest) > BUDGET and (dest / "viewer/maps").exists():
            shutil.rmtree(dest / "viewer/maps")
            print(f"pr-{n}: without its maps, for space")
        if used + size(dest) > BUDGET:
            shutil.rmtree(dest)
            left_out.append(n)
            print(f"pr-{n}: left out, the site would pass {BUDGET >> 20} MB")
            continue
        used += size(dest)
        shown.append(n)
        print(f"pr-{n}: added")
    print(f"site: {used >> 20} MB")
    if "GITHUB_OUTPUT" in os.environ:
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"previews={' '.join(map(str, shown))}\nleft_out={' '.join(map(str, left_out))}\n")


if __name__ == "__main__":
    main()
