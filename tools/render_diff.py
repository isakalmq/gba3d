#!/usr/bin/env python3
"""Before and after pictures of the 3D view: renders a fixed set of maps with two builds of
the client and shows what changed, side by side (CI's `renders` job posts them on each PR).

    tools/render_diff.py render OUT [--maps A,B] [--godot godot] [--project godot]
        renders the maps with the client in PROJECT (needs `make client` and `make godot`
        there, and build/emerald.gba) into OUT, one PNG per map and view
    tools/render_diff.py compare BEFORE AFTER OUT [--title TEXT] [--link URL]
        compares two such folders: OUT/index.html with every map, OUT/<map>.jpg (before |
        after | changed pixels in red) for each map that changed, and OUT/summary.md for a
        PR comment

The map renderer stops the shaders' clock, so the water and other animated shaders stand still
and the same build gives the same pictures; any pixel that differs is the change's. Render both
sides with the same --maps and --jobs: which maps a process drew before can flip a few pixels
where two surfaces lie at the same depth.

For a local before and after of your own change: render with main's client, then with
yours, then compare (a worktree keeps main's build apart):

    git worktree add build/before origin/main
    tools/import_state.sh save build/import.tar     # optional: import only what differs
    tools/import_state.sh load build/import.tar build/before
    make -C build/before client godot
    tools/render_diff.py render /tmp/before --project build/before/godot
    tools/render_diff.py render /tmp/after
    tools/render_diff.py compare /tmp/before /tmp/after /tmp/renders   # open /tmp/renders/index.html
"""

import argparse
import hashlib
import html
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Outdoor maps that between them show most of what the 3D view draws: buildings and props
# (Littleroot, Oldale, Petalburg, Rustboro), grass and trees (Route 101, 104), sea, beaches
# and sea rocks (Route 104, 105, 109), cliffs and ledges (Route 113, Fallarbor, Mt. Chimney
# and its foot on Route 112), tiers of cliffs down to water (Route 119, Mossdeep), layered
# cliffs (Route 114), ash (Route 113), the stone plateau and boulders (Route 115) houses
# and bridges up in the trees (Fortree), a wood on an island (Dewford) and the white crater,
# inside (Sootopolis) and out (Route 126).
MAPS = [
    "LITTLEROOT_TOWN",
    "OLDALE_TOWN",
    "ROUTE101",
    "ROUTE104",
    "PETALBURG_CITY",
    "RUSTBORO_CITY",
    "ROUTE105",
    "ROUTE109",
    "ROUTE112",
    "ROUTE113",
    "ROUTE114",
    "ROUTE115",
    "ROUTE116",
    "ROUTE119",
    "FORTREE_CITY",
    "LILYCOVE_CITY",
    "FALLARBOR_TOWN",
    "MOSSDEEP_CITY",
    "SLATEPORT_CITY",
    "DEWFORD_TOWN",
    "VERDANTURF_TOWN",
    "MAUVILLE_CITY",
    "LAVARIDGE_TOWN",
    "EVER_GRANDE_CITY",
    "SOOTOPOLIS_CITY",
    "ROUTE126",
    "MT_CHIMNEY",
    "BATTLE_FRONTIER_OUTSIDE_WEST",
    "BATTLE_FRONTIER_OUTSIDE_EAST",
]
VIEWS = "game"
THRESHOLD = 8  # a channel difference above this counts as a changed pixel


def user_folder(project: Path, job: int) -> dict[str, str]:
    """The environment that gives one render process its own user folder, kept in build/. Godot's
    shader cache is in there, and it isn't safe to share: a process that reads a shader another
    is still writing can go on without it, and draw its maps without shadows."""
    name = f"{hashlib.sha256(str(project).encode()).hexdigest()[:12]}-{job}"
    folder = ROOT / "build/render-user" / name
    folder.mkdir(parents=True, exist_ok=True)
    return {**os.environ, "XDG_DATA_HOME": str(folder)}


def render(args):
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        # one Xvfb for every Godot: two starting together can pick the same display
        xvfb = ["xvfb-run", "-a", "-s", "-screen 0 1280x800x24", sys.executable]
        sys.exit(subprocess.run(xvfb + sys.argv).returncode)
    names = [m for m in args.maps.split(",") if m]
    views = [v for v in args.views.split(",") if v]
    if not names or not views:
        sys.exit("render_diff: select at least one map and view")
    rom = Path(args.rom).resolve()
    if not rom.exists():
        sys.exit(f"render_diff: no ROM at {rom} (make rom)")
    out = Path(args.out).resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    project = Path(args.project).resolve()
    cmd = [
        args.godot,
        "--audio-driver",
        "Dummy",
        "--fixed-fps",
        "60",
        "--path",
        str(project),
        "--rendering-driver",
        "opengl3",
        "--",
        "--render-maps",
        str(out),
        "--rom",
        str(rom),
        "--views",
        args.views,
        "--maps",
    ]
    # Every --jobs'th map to each process
    jobs = max(1, min(args.jobs, len(names)))
    procs = [
        subprocess.Popen(cmd + [",".join(names[i::jobs])], stdin=subprocess.DEVNULL, env=user_folder(project, i))
        for i in range(jobs)
    ]
    if any([p.wait() != 0 for p in procs]):
        sys.exit("render_diff: the renderer failed (did `make client` and `make godot` run for that project?)")

    # The base revision can predate the renderer's output checks.
    check_outputs(out, names, views)


def check_outputs(folder: Path, maps: list[str], views: list[str]) -> None:
    rendered = load(folder)
    for name in maps:
        for view in views:
            image = rendered.get((name, view))
            if image is None or not image.is_file() or not image.stat().st_size:
                sys.exit(f"render_diff: missing render for {name} ({view}) in {folder}")


def load(folder: Path):
    """{(map name, view): png path} for a render folder."""
    found = {}
    for meta in sorted(folder.glob("*.json")):
        m = json.loads(meta.read_text())
        for v in m["views"]:
            found[(m["name"], v["view"])] = folder / v["image"]
    return found


def compare(args):
    from PIL import Image, ImageChops

    before, after, out = Path(args.before), Path(args.after), Path(args.out)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    b, a = load(before), load(after)
    rows = []  # (name, view, status, changed fraction or None, image file or None)
    for key in sorted(set(b) | set(a)):
        name, view = key
        if key not in b or key not in a:
            rows.append((name, view, "only after" if key in a else "only before", None, None))
            continue
        ib, ia = Image.open(b[key]).convert("RGBA"), Image.open(a[key]).convert("RGBA")
        if ib.size != ia.size:
            # a different size is a change in itself: show both, padded to the larger
            w, h = max(ib.width, ia.width), max(ib.height, ia.height)
            pb, pa = Image.new("RGBA", (w, h)), Image.new("RGBA", (w, h))
            pb.paste(ib), pa.paste(ia)
            ib, ia = pb, pa
        diff = ImageChops.difference(ib, ia).convert("RGB").convert("L").point(lambda v: 255 if v > THRESHOLD else 0)
        changed = sum(diff.histogram()[255:])
        drawn = sum(
            ImageChops.lighter(ib.getchannel("A"), ia.getchannel("A")).point(lambda v: 1 if v else 0).histogram()[1:]
        )
        frac = changed / max(1, drawn)
        if changed == 0:
            rows.append((name, view, "unchanged", 0.0, None))
            continue
        # before | after | after, dimmed, with the changed pixels in red
        bg = Image.new("RGBA", ia.size, (40, 40, 40, 255))
        sb, sa = Image.alpha_composite(bg, ib).convert("RGB"), Image.alpha_composite(bg, ia).convert("RGB")
        marked = Image.blend(sa, Image.new("RGB", sa.size, (0, 0, 0)), 0.6)
        marked.paste(Image.new("RGB", sa.size, (255, 40, 40)), mask=diff)
        sheet = Image.new("RGB", (sa.width * 3 + 16, sa.height), (255, 255, 255))
        for i, im in enumerate((sb, sa, marked)):
            sheet.paste(im, (i * (sa.width + 8), 0))
        # keep the page light: at most 2400 px across
        if sheet.width > 2400:
            sheet = sheet.resize((2400, round(sheet.height * 2400 / sheet.width)), Image.LANCZOS)
        file = f"{name}_{view}.jpg"
        sheet.save(out / file, quality=85)
        rows.append((name, view, "changed", frac, file))

    changed = [r for r in rows if r[2] != "unchanged"]
    title = args.title or "3D view: before and after"
    # the page
    parts = [
        f"<!doctype html><meta charset=utf-8><title>{html.escape(title)}</title>",
        "<style>body{font:15px system-ui,sans-serif;margin:24px;background:#fafafa}"
        "img{max-width:100%;border:1px solid #ccc}td,th{padding:2px 10px;text-align:left}"
        "h2{margin-top:32px}</style>",
        f"<h1>{html.escape(title)}</h1>",
        "<p>Each map rendered by the client before and after the change (no people, as the map "
        "loads). Changed maps show <b>before | after | the changed pixels in red</b>.</p><table>"
        "<tr><th>Map</th><th>View</th><th>Changed</th></tr>",
    ]
    for name, view, status, frac, file in rows:
        what = f"{frac:.1%} of the drawn pixels" if status == "changed" else status
        cell = f'<a href="#{html.escape(name)}_{view}">{html.escape(name)}</a>' if file else html.escape(name)
        parts.append(f"<tr><td>{cell}</td><td>{view}</td><td>{what}</td></tr>")
    parts.append("</table>")
    for name, view, status, frac, file in rows:
        if file:
            parts.append(
                f'<h2 id="{html.escape(name)}_{view}">{html.escape(name)} ({view}): {frac:.1%} changed</h2>'
                f'<a href="{file}"><img src="{file}" loading=lazy></a>'
            )
    (out / "index.html").write_text("\n".join(parts) + "\n")

    # the PR comment
    lines = [f"**{title}**", ""]
    if not changed:
        lines.append(f"No change in the {len(rows)} rendered map view(s).")
    else:
        link = args.link.rstrip("/") + "/" if args.link else ""
        lines.append(
            f"{len(changed)} of {len(rows)} map view(s) changed"
            + (f": [see them side by side]({link})" if link else "")
            + "."
        )
        lines.append("")
        lines.append("| Map | View | Changed |")
        lines.append("|---|---|---|")
        for name, view, status, frac, file in changed:
            what = f"{frac:.1%} of the drawn pixels" if status == "changed" else status
            label = f"[{name}]({link}#{name}_{view})" if link and file else name
            lines.append(f"| {label} | {view} | {what} |")
        unchanged = [r[0] for r in rows if r[2] == "unchanged"]
        if unchanged:
            lines.append("")
            lines.append("Unchanged: " + ", ".join(unchanged) + ".")
    (out / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("render")
    r.add_argument("out")
    r.add_argument("--maps", default=",".join(MAPS))
    r.add_argument("--views", default=VIEWS)
    r.add_argument("--jobs", type=int, default=3, help="Godot processes to split the maps over")
    r.add_argument("--godot", default=os.environ.get("GODOT", "godot"))
    r.add_argument("--project", default=str(ROOT / "godot"))
    r.add_argument("--rom", default=os.environ.get("EMERALD_ROM", str(ROOT / "build/emerald.gba")))
    c = sub.add_parser("compare")
    c.add_argument("before")
    c.add_argument("after")
    c.add_argument("out")
    c.add_argument("--title")
    c.add_argument("--link", help="where OUT will be published, for the summary's links")
    args = ap.parse_args()
    render(args) if args.cmd == "render" else compare(args)


if __name__ == "__main__":
    main()
