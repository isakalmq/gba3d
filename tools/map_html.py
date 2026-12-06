#!/usr/bin/env python3
"""Write an HTML page per map layout: the game's rendering with layers to turn on and off.

    python tools/map_html.py POKEEMERALD_DIR Route116 [Route103 ...] [-o DIR] [--dir HEIGHTS]

Layers: heights (the height map, coloured, with its tokens), metatile ids (hex), tile
coordinates, ground (each quadrant's class from tiles_bpee.json), objects (each quadrant's
object), collision (blocked tiles), elevation (the game's per-tile elevation), behaviours
(other than MB_NORMAL), seeder hints (what the tile rules' heights section says of a tile:
rock top, lip, a rock face's rise, a ledge), the height check's errors, and a grid. Hover a
tile for all of it at once. One self-contained file per layout (default: map_html/ under
the current folder); needs Pillow.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import heights as H  # noqa: E402
from gen_tile_classes import COLOURS, OBJECT_COLOURS, Pair, draw_map  # noqa: E402

METATILES_IN_PRIMARY = 512


def objects_of(game: H.Game, lay: H.Layout) -> list[list[str]]:
    """Per tile, each quadrant's object label from tiles_bpee.json ("" for none; the top
    layer's where both layers have one)."""
    objs = json.loads(H.TILES.read_text())["objects"]
    labels = objs["labels"]
    out = []
    for b in lay.blocks:
        mt = b & 0x3FF
        ts, i = (lay.primary, mt) if mt < METATILES_IN_PRIMARY else (lay.secondary, mt - METATILES_IN_PRIMARY)
        rows = objs["tilesets"].get(ts)
        row = rows[i] if rows and i < len(rows) else "." * 8
        out.append([labels.get(row[4 + q], labels.get(row[q], "")) if row[4 + q] != "." else labels.get(row[q], "")
                    for q in range(4)])
    return out


def hints_of(lay: H.Layout) -> list[str]:
    """Per tile, what the rules' heights section and the seeder make of it."""
    ledges = lay.ledges()
    out = []
    for y in range(lay.h):
        for x in range(lay.w):
            h = []
            if (x, y) in ledges:
                k, r = ledges[(x, y)]
                h.append(f"ledge {r.lower() if k == 'outer' else r}")
            if lay.rocky(x, y) and lay.rock_top(x, y):
                h.append("lip" if lay.rock_lip(x, y) else "top")
            elif lay.rock(x, y) and (x, y) not in ledges:
                h.append("face " + (lay.rock_face(x, y) or "N"))
            out.append(" ".join(h))
    return out


def page(game: H.Game, lay: H.Layout, hf: H.HeightFile | None, errs) -> str:
    from PIL import Image
    p, s = lay.primary, lay.secondary
    pair = Pair(game.decomp, {p: {"path": game.tileset_dir(p)}, s: {"path": game.tileset_dir(s)}}, p, s)
    img = draw_map(pair, lay.blocks, lay.w, lay.h)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    tiles = []
    res = H.resolve(hf) if hf else {}
    objs = objects_of(game, lay)
    hints = hints_of(lay)
    for y in range(lay.h):
        for x in range(lay.w):
            k = y * lay.w + x
            t = {"m": lay.blocks[k] & 0x3FF, "c": lay.collision(x, y), "e": lay.elevation(x, y),
                 "b": lay.beh(x, y).removeprefix("MB_"), "g": lay.ground(x, y) or [], "o": objs[k], "n": hints[k]}
            if hf:
                c = hf.cells[y][x]
                t["t"] = c.token()
                t["h"] = H.surface(hf, res, x, y)
                if not c.flat:
                    r = res.get((x, y))
                    t["s"] = [r[0], r[1]] if r else None
            tiles.append(t)
    data = {"name": lay.name, "w": lay.w, "h": lay.h, "primary": p, "secondary": s, "tiles": tiles,
            "errors": [[x, y, m] for (x, y), m in errs],
            "ground": {k: "rgb%s" % (v,) for k, v in COLOURS.items()},
            "objects": {k: "rgb%s" % (v,) for k, v in OBJECT_COLOURS.items()}}
    return (TEMPLATE.replace("__NAME__", lay.name)
            .replace("__IMG__", base64.b64encode(buf.getvalue()).decode())
            .replace("__DATA__", json.dumps(data, separators=(",", ":"))))


TEMPLATE = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>__NAME__</title>
<style>
 body { margin: 0; font: 13px system-ui, sans-serif; background: #222; color: #ddd; }
 #bar { position: fixed; top: 0; left: 0; right: 0; z-index: 2; background: #333; padding: 6px 10px;
        display: flex; flex-wrap: wrap; gap: 4px 14px; align-items: center; border-bottom: 1px solid #555; }
 #bar label { white-space: nowrap; cursor: pointer; }
 #bar b { margin-right: 6px; }
 #wrap { position: relative; margin-top: 72px; }
 #wrap img, #wrap canvas { position: absolute; left: 0; top: 0; image-rendering: pixelated; }
 #info { position: fixed; right: 10px; bottom: 10px; z-index: 2; background: rgba(20,20,20,.92); padding: 8px 10px;
         border: 1px solid #666; border-radius: 4px; white-space: pre; font: 12px ui-monospace, monospace; pointer-events: none; }
 #legend { position: fixed; left: 10px; bottom: 10px; z-index: 2; background: rgba(20,20,20,.92); padding: 6px 8px;
           border: 1px solid #666; border-radius: 4px; font-size: 12px; display: none; }
 .sw { display: inline-block; width: 10px; height: 10px; margin-right: 4px; border: 1px solid #000; vertical-align: -1px; }
</style></head><body>
<div id="bar"><b>__NAME__</b><span id="toggles"></span>
 <label>opacity <input id="op" type="range" min="0.1" max="1" step="0.05" value="0.65"></label>
 <label>zoom <select id="zoom"><option>2</option><option selected>3</option><option>4</option><option>5</option></select></label>
</div>
<div id="wrap"><img id="map" src="data:image/png;base64,__IMG__"></div>
<div id="info">hover a tile</div><div id="legend"></div>
<script>
const D = __DATA__;
const LAYERS = [
  ["map", "map", true], ["heights", "heights", true], ["hex", "metatile ids", false], ["coords", "coordinates", false],
  ["ground", "ground", false], ["objects", "objects", false], ["collision", "collision", false],
  ["elevation", "elevation", false], ["behavior", "behaviours", false], ["hints", "seeder hints", false],
  ["errors", "check errors", true], ["grid", "grid", false]];
const STACK = ["heights", "ground", "objects", "collision", "grid", "heightsText", "hex", "coords", "elevation",
               "behavior", "hints", "errors"];
const OPAQUE = new Set(["hex", "coords", "errors", "grid", "elevation", "behavior", "hints"]);  // text and lines
const wrap = document.getElementById("wrap"), img = document.getElementById("map");
let Z = 3, T = 48;
const canvases = {};
const on = {};
const tile = (x, y) => D.tiles[y * D.w + x];

function heightColour(h) {
  const stops = [[-1, [40, 80, 200]], [0, [60, 150, 70]], [1, [200, 200, 70]], [2, [170, 100, 50]], [3, [230, 230, 230]],
                 [6, [120, 120, 255]]];
  if (h <= stops[0][0]) return `rgb(${stops[0][1]})`;
  for (let i = 1; i < stops.length; i++) {
    const [h0, c0] = stops[i - 1], [h1, c1] = stops[i];
    if (h <= h1) { const t = (h - h0) / (h1 - h0); return `rgb(${c0.map((a, j) => Math.round(a + (c1[j] - a) * t))})`; }
  }
  return `rgb(${stops[stops.length - 1][1]})`;
}

function text(c, s, x, y, colour, size, align) {
  c.font = `${size}px ui-monospace, monospace`; c.textAlign = align || "left"; c.textBaseline = "top";
  c.lineWidth = 3; c.strokeStyle = "rgba(0,0,0,.85)"; c.strokeText(s, x, y); c.fillStyle = colour; c.fillText(s, x, y);
}

const draw = {
  heights(c) {
    if (!D.tiles[0].t) { text(c, "no height map", 4, 4, "#f66", 14); return; }
    for (let y = 0; y < D.h; y++) for (let x = 0; x < D.w; x++) {
      const t = tile(x, y), X = x * T, Y = y * T;
      if (t.t.match(/^-?[\d.]+$/)) { c.fillStyle = heightColour(t.h); c.fillRect(X, Y, T, T); }
      else if (t.s) {
        // a transition: shaded from its low side to its high side
        const r = t.t.toUpperCase(), vx = r.includes("E") ? 1 : r.includes("W") ? -1 : 0,
              vy = r.includes("S") ? 1 : r.includes("N") ? -1 : 0, cx = X + T / 2, cy = Y + T / 2;
        const grad = c.createLinearGradient(cx - vx * T / 2, cy - vy * T / 2, cx + vx * T / 2, cy + vy * T / 2);
        grad.addColorStop(0, heightColour(t.s[0])); grad.addColorStop(1, heightColour(t.s[1]));
        c.fillStyle = grad; c.fillRect(X, Y, T, T);
      } else { c.fillStyle = "#f0f"; c.fillRect(X, Y, T, T); }
      if (t.c && t.t.match(/^-?[\d.]+$/)) { c.fillStyle = "rgba(0,0,0,.18)"; c.fillRect(X, Y, T, T); }
    }
  },
  heightsText(c) {
    if (!D.tiles[0].t) return;
    for (let y = 0; y < D.h; y++) for (let x = 0; x < D.w; x++) {
      const t = tile(x, y);
      text(c, t.t, x * T + T / 2, y * T + T / 2 - 7, t.s === null ? "#f44" : "#fff", 13, "center");
    }
  },
  hex(c) { for (let y = 0; y < D.h; y++) for (let x = 0; x < D.w; x++)
    text(c, tile(x, y).m.toString(16).toUpperCase().padStart(3, "0"), x * T + 2, y * T + 2, "#ff4", 11); },
  coords(c) { for (let y = 0; y < D.h; y++) for (let x = 0; x < D.w; x++)
    text(c, `${x},${y}`, x * T + 2, y * T + T - 13, "#9ff", 10); },
  ground(c) { quads(c, t => t.g, D.ground); },
  objects(c) { quads(c, t => t.o.map(o => o.split(":")[0]), D.objects); },
  collision(c) {
    c.strokeStyle = "rgba(255,60,60,.9)"; c.lineWidth = 2;
    for (let y = 0; y < D.h; y++) for (let x = 0; x < D.w; x++) if (tile(x, y).c) {
      const X = x * T, Y = y * T; c.fillStyle = "rgba(255,0,0,.25)"; c.fillRect(X, Y, T, T);
      c.beginPath(); c.moveTo(X + 4, Y + 4); c.lineTo(X + T - 4, Y + T - 4); c.moveTo(X + T - 4, Y + 4); c.lineTo(X + 4, Y + T - 4); c.stroke();
    }
  },
  elevation(c) { for (let y = 0; y < D.h; y++) for (let x = 0; x < D.w; x++)
    text(c, "e" + tile(x, y).e, x * T + T - 3, y * T + 2, "#fc8", 10, "right"); },
  behavior(c) { for (let y = 0; y < D.h; y++) for (let x = 0; x < D.w; x++) {
    const b = tile(x, y).b; if (b && b !== "NORMAL") text(c, b.slice(0, 8), x * T + 2, y * T + T / 2 + 5, "#f9f", 9); } },
  hints(c) { for (let y = 0; y < D.h; y++) for (let x = 0; x < D.w; x++) {
    const n = tile(x, y).n; if (n) text(c, n, x * T + 2, y * T + 14, n.startsWith("face") ? "#fb6" : n.startsWith("ledge") ? "#6cf" : "#bf8", 10); } },
  errors(c) { c.strokeStyle = "#f22"; c.lineWidth = 3; for (const [x, y] of D.errors) c.strokeRect(x * T + 1.5, y * T + 1.5, T - 3, T - 3); },
  grid(c) { c.strokeStyle = "rgba(0,0,0,.45)"; c.lineWidth = 1; c.beginPath();
    for (let x = 0; x <= D.w; x++) { c.moveTo(x * T + .5, 0); c.lineTo(x * T + .5, D.h * T); }
    for (let y = 0; y <= D.h; y++) { c.moveTo(0, y * T + .5); c.lineTo(D.w * T, y * T + .5); } c.stroke(); },
};

function quads(c, get, colours) {
  for (let y = 0; y < D.h; y++) for (let x = 0; x < D.w; x++) {
    const q = get(tile(x, y));
    for (let i = 0; i < 4; i++) {
      if (!q[i]) continue;
      c.fillStyle = colours[q[i]] || "#f0f";
      c.fillRect(x * T + (i & 1) * T / 2, y * T + (i >> 1) * T / 2, T / 2, T / 2);
    }
  }
}

function build() {
  T = 16 * Z;
  img.style.width = D.w * T + "px"; img.style.height = D.h * T + "px";
  wrap.style.width = D.w * T + "px"; wrap.style.height = D.h * T + "px";
  // filled layers under the lines and text (the height tokens on a canvas of their own, so
  // the opacity doesn't fade them)
  for (const id of STACK) {
    let cv = canvases[id];
    if (!cv) { cv = canvases[id] = document.createElement("canvas"); wrap.appendChild(cv); }
    cv.width = D.w * T; cv.height = D.h * T;
    draw[id](cv.getContext("2d"));
  }
  apply();
}

function apply() {
  const op = +document.getElementById("op").value;
  img.style.display = on.map ? "" : "none";
  for (const [id] of LAYERS) if (canvases[id]) {
    canvases[id].style.display = on[id] ? "" : "none";
    canvases[id].style.opacity = OPAQUE.has(id) ? 1 : op;
  }
  canvases.heightsText.style.display = on.heights ? "" : "none";
  const lg = document.getElementById("legend"), kinds = on.objects ? D.objects : on.ground ? D.ground : null;
  lg.style.display = kinds ? "" : "none";
  if (kinds) lg.innerHTML = Object.entries(kinds).map(([k, v]) => `<span class="sw" style="background:${v}"></span>${k}`).join("<br>");
}

const tg = document.getElementById("toggles");
for (const [id, label, def] of LAYERS) {
  on[id] = def;
  const l = document.createElement("label");
  l.innerHTML = `<input type="checkbox" ${def ? "checked" : ""}> ${label}`;
  l.firstChild.onchange = e => { on[id] = e.target.checked; apply(); };
  tg.appendChild(l); tg.appendChild(document.createTextNode(" "));
}
document.getElementById("op").oninput = apply;
document.getElementById("zoom").onchange = e => { Z = +e.target.value; build(); };

wrap.onmousemove = e => {
  const r = wrap.getBoundingClientRect(), x = Math.floor((e.clientX - r.left) / T), y = Math.floor((e.clientY - r.top) / T);
  if (x < 0 || y < 0 || x >= D.w || y >= D.h) return;
  const t = tile(x, y), errs = D.errors.filter(([ex, ey]) => ex === x && ey === y).map(e => "\n! " + e[2]).join("");
  const sp = t.s ? ` (${t.s[0]}..${t.s[1]})` : t.s === null ? " (unresolved)" : "";
  document.getElementById("info").textContent =
    `(${x}, ${y})  metatile 0x${t.m.toString(16).toUpperCase().padStart(3, "0")} ${t.m < 512 ? D.primary : D.secondary}\n` +
    `behaviour ${t.b}  collision ${t.c}  elevation ${t.e}\n` +
    (t.t !== undefined ? `height ${t.t}${sp}${t.h != null ? "  centre " + +t.h.toFixed(2) : ""}\n` : "") +
    `ground  ${t.g.join(" ") || "-"}\nobjects ${t.o.map(o => o || ".").join(" ")}\n` +
    (t.n ? `seeder  ${t.n}\n` : "") + errs;
};
build();
</script></body></html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("decomp", type=Path)
    ap.add_argument("maps", nargs="+", help="layout names (Route116)")
    ap.add_argument("-o", "--out", type=Path, default=Path("map_html"), help="where to write the pages")
    ap.add_argument("--dir", type=Path, default=H.HEIGHTS, help="the height maps' folder")
    args = ap.parse_args()
    game = H.Game(args.decomp)
    files = {p.stem: H.HeightFile.read(p) for p in sorted(args.dir.glob("*.txt"))}
    args.out.mkdir(parents=True, exist_ok=True)
    for n in args.maps:
        if n not in game.by_name:
            raise SystemExit(f"no layout {n}")
        lay = game.layout(n)
        hf = files.get(n)
        errs = H.check(game, lay, hf, files) if hf else []
        path = args.out / f"{n}.html"
        path.write_text(page(game, lay, hf, errs))
        print(f"wrote {path}" + ("" if hf else " (no height map)"))


if __name__ == "__main__":
    main()
