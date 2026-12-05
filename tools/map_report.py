#!/usr/bin/env python3
"""Draw where MapShape's checks fail, on the GBA's own tiles, as one HTML page.

    dotnet run --project tools/mapcheck -- POKEEMERALD --out build/mapcheck
    python3 tools/map_report.py build/mapcheck [--rules face,stairs] [--maps Route111_Layout,...]

Reads build/mapcheck/maps.json (written by tools/mapcheck) and writes index.html plus one
image per spot into the same folder. Each spot is a GBA screen (15x10 tiles) around one or
more failures: the map as the GBA draws it on the left; on the right the same tiles tinted
by solved level (light = low, dark = high), each tile's level, and a ring with the rule's
letter on every failed tile. Maps are listed worst first.

Needs Pillow and the pokeemerald checkout mapcheck read (its path is in maps.json).
"""
import argparse
import html
import json
from pathlib import Path

from PIL import Image, ImageDraw

from gen_tile_shapes import Tilesets

SCREEN = (15, 10)       # tiles in a GBA screen
SCALE = 2
T = 16 * SCALE
# levels: one hue, light to dark (sequential); failures: the critical red, with a letter
RAMP = ["#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced",
        "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"]
RING = "#dc3c3d"
RULES = {"cliff": "C", "step": "W", "stairs": "S", "face": "F", "ledge": "L"}
ABOUT = {
    "cliff": "a south-facing cliff the solved heights contradict",
    "step": "two tiles the game lets you walk between are at different heights",
    "stairs": "stairs that don't climb, or don't meet the ground at both ends",
    "face": "a cliff face no higher than the walkable ground in front of it",
    "ledge": "a ledge jump that lands higher, or more than a level lower",
}


def rgb(h: str) -> tuple[int, int, int]:
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def windows(fails: list[dict], w: int, h: int) -> list[tuple[int, int, list[dict]]]:
    """Cover the failures with screens: each centred on the first failure not yet covered."""
    sw, sh = min(SCREEN[0], w), min(SCREEN[1], h)
    left = sorted(fails, key=lambda f: (f["y"], f["x"]))
    out = []
    while left:
        f = left[0]
        x0 = max(0, min(w - sw, f["x"] - sw // 2))
        y0 = max(0, min(h - sh, f["y"] - sh // 2))
        inside = [g for g in left if x0 <= g["x"] < x0 + sw and y0 <= g["y"] < y0 + sh]
        left = [g for g in left if g not in inside]
        out.append((x0, y0, inside))
    return out


def tile(ts: Tilesets, mt: int) -> Image.Image:
    cache = ts.__dict__.setdefault("_scaled", {})
    if mt not in cache:
        known = mt % 512 < ts.count(mt >= 512)
        cache[mt] = ts.image(mt).resize((T, T), Image.NEAREST) if known else Image.new("RGB", (T, T), "#777")
    return cache[mt]


def render(ts: Tilesets, blocks: list[int], m: dict, x0: int, y0: int, fails: list[dict]) -> Image.Image:
    w = m["width"]
    sw, sh = min(SCREEN[0], w), min(SCREEN[1], m["height"])
    plain = Image.new("RGB", (sw * T, sh * T))
    for y in range(sh):
        for x in range(sw):
            mt = blocks[(y0 + y) * w + x0 + x] & 0x3FF
            plain.paste(tile(ts, mt), (x * T, y * T))
    tinted = plain.copy()
    dr = ImageDraw.Draw(tinted, "RGBA")
    for y in range(sh):
        for x in range(sw):
            i = (y0 + y) * w + x0 + x
            top, bottom, kind = m["top"][i], m["bottom"][i], m["kind"][i]
            dr.rectangle((x * T, y * T, x * T + T - 1, y * T + T - 1), fill=rgb(RAMP[min(top, len(RAMP) - 1)]) + (150,))
            label = f"{bottom}-{top}" if kind == "=" else f"{top}{'' if kind in '.#' else kind}"
            dr.text((x * T + 3, y * T + 2), label, fill="white", stroke_width=2, stroke_fill="black")
    for f in fails:
        cx, cy = (f["x"] - x0) * T, (f["y"] - y0) * T
        dr.ellipse((cx + 1, cy + 1, cx + T - 2, cy + T - 2), outline=RING, width=3)
        dr.text((cx + T - 10, cy + T - 13), RULES[f["rule"]], fill=RING, stroke_width=2, stroke_fill="white")
    out = Image.new("RGB", (2 * sw * T + 8, sh * T), "white")
    out.paste(plain, (0, 0))
    out.paste(tinted, (sw * T + 8, 0))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir", type=Path, help="the folder tools/mapcheck --out wrote maps.json to")
    ap.add_argument("--rules", default=",".join(RULES), help="rules to show (default: all)")
    ap.add_argument("--maps", help="only these layouts (comma-separated)")
    a = ap.parse_args()
    rules = set(a.rules.split(","))
    only = set(a.maps.split(",")) if a.maps else None
    data = json.loads((a.dir / "maps.json").read_text())
    decomp = Path(data["decomp"])

    maps = []
    for m in data["maps"]:
        fails = [f for f in m["failures"] if f["rule"] in rules]
        if fails and (only is None or m["name"] in only):
            maps.append((m, fails))
    maps.sort(key=lambda mf: -len(mf[1]))

    shown = sorted(rules, key=list(RULES).index)
    body = [f"<h1>MapShape checks: {len(maps)} maps with failures</h1>",
            "<p>Left: the map as the GBA draws it. Right: tinted by solved level (light = low, dark = high), "
            "with each tile's level (stairs: bottom-top; | face, ^ rim, - plateau top, = stairs). "
            "Failed tiles are ringed, with the rule's letter:</p><ul>"]
    body += [f"<li><b>{RULES[r]}</b> {r}: {ABOUT[r]}</li>" for r in shown]
    body.append("</ul><p class=ramp>Levels: " + "".join(
        f"<span style='background:{c};color:{'#000' if i < 6 else '#fff'}'>{i}</span>" for i, c in enumerate(RAMP)) + "+</p>")
    body.append("<table><tr><th>map</th>" + "".join(f"<th>{r}</th>" for r in shown) + "</tr>")
    for m, fails in maps:
        body.append(f"<tr><td><a href='#{m['name']}'>{m['name']}</a></td>"
                    + "".join(f"<td>{sum(f['rule'] == r for f in fails) or ''}</td>" for r in shown) + "</tr>")
    body.append("</table>")

    count = 0
    for m, fails in maps:
        try:
            ts = Tilesets(decomp, m["secondary"])
        except (OSError, SystemExit):   # a checkout without that tileset's graphics: draw it blank
            ts = Tilesets(decomp, None)
        raw = (decomp / m["blockdata"]).read_bytes()
        blocks = [raw[i] | raw[i + 1] << 8 for i in range(0, len(raw) - 1, 2)]
        body.append(f"<h2 id='{m['name']}'>{m['name']} <small>{m['width']}x{m['height']}, {m['secondary']}</small></h2>")
        for x0, y0, inside in windows(fails, m["width"], m["height"]):
            img = f"{m['name']}_{x0}_{y0}.png"
            render(ts, blocks, m, x0, y0, inside).save(a.dir / img)
            count += 1
            notes = "".join(f"<li>{html.escape(f['rule'])} ({f['x']},{f['y']}) {html.escape(f['note'])}</li>" for f in inside)
            body.append(f"<div class=spot><img src='{img}' loading=lazy>"
                        f"<p>x {x0}-{x0 + SCREEN[0] - 1}, y {y0}-{y0 + SCREEN[1] - 1}</p><ul>{notes}</ul></div>")

    style = ("body{font:14px sans-serif;margin:2em;color:#222}table{border-collapse:collapse}"
             "td,th{padding:2px 10px;text-align:right}td:first-child,th:first-child{text-align:left}"
             "tr:nth-child(even){background:#f3f3f3}.spot{margin:1em 0 2em}.spot img{max-width:100%}"
             ".spot p{margin:.3em 0;color:#666}.spot ul{margin:.2em 0;font:12px monospace}"
             ".ramp span{display:inline-block;width:1.6em;text-align:center}")
    (a.dir / "index.html").write_text(
        f"<!DOCTYPE html><html><head><meta charset=utf-8><title>MapShape checks</title><style>{style}</style></head>"
        f"<body>{''.join(body)}</body></html>\n")
    print(f"{len(maps)} maps, {count} spots -> {a.dir / 'index.html'}")


if __name__ == "__main__":
    main()
