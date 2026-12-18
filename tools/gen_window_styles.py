#!/usr/bin/env python3
"""Generate godot/assets/ui/windows_bpee.json, the client's window styles, from a
pokeemerald checkout's window graphics.

    python tools/gen_window_styles.py POKEEMERALD_DIR [-o godot/assets/ui/windows_bpee.json]

Needs Pillow. The client draws its own smooth windows (DialogueBox, client/src/window_style.cpp) rather
than the GBA's tiles, but takes their look from the game: for each frame it reads the
colours a slice through the middle of the top edge and of the left edge crosses, from the
outside in, and how wide each band is in GBA pixels. Patterns in ornate frames come out as
stripes of their colours. The output holds only colours and widths, no game graphics.

Which window uses which style is part of the file too, because games differ: Emerald's
dialogue box always uses its own message box frame, and the player's FRAME option
(Type 1-20) styles the standard windows (menus, yes/no). A game whose option styles the
dialogue box would write "dialogue": "frame".

The map name pop-up has a look per theme (wood, marble...), which the game picks by location;
its styles are "map_popup_<theme>".
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image

FRAMES = 20  # include/text_window.h: WINDOW_FRAMES_COUNT
LINE_PX = 16  # a line of text in a field message (and menu row), in GBA pixels


def hexcolor(pal: list[int], i: int) -> str:
    return "#%02x%02x%02x" % tuple(pal[i * 3 : i * 3 + 3])


def runs(column: list[int]) -> list[tuple[int, int]]:
    """Palette index runs from the outside in, without the transparent outside."""
    out: list[tuple[int, int]] = []
    for c in column:
        if c == 0 and not out:
            continue
        if out and out[-1][0] == c:
            out[-1] = (c, out[-1][1] + 1)
        else:
            out.append((c, 1))
    return out


def merge(side: list[tuple[int, int]], top: list[tuple[int, int]]) -> list[tuple[int, int, int]]:
    """One list of bands (index, side width, top width) for both edges: bands the edges share
    (longest common subsequence of their colours) line up, the others have width 0 on the
    edge that lacks them."""
    n, m = len(side), len(top)
    L = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            L[i][j] = L[i + 1][j + 1] + 1 if side[i][0] == top[j][0] else max(L[i + 1][j], L[i][j + 1])
    out, i, j = [], 0, 0
    while i < n or j < m:
        if i < n and j < m and side[i][0] == top[j][0]:
            out.append((side[i][0], side[i][1], top[j][1]))
            i += 1
            j += 1
        elif j >= m or (i < n and L[i + 1][j] >= L[i][j + 1]):
            out.append((side[i][0], side[i][1], 0))
            i += 1
        else:
            out.append((top[j][0], 0, top[j][1]))
            j += 1
    return out


def arrow_colors(path: Path, pal: list[int]) -> tuple[str, str]:
    """The text printer's down arrow (graphics/fonts/down_arrow.png): an outlined shape whose
    pixels are indices into the text palette. Returns (fill, outline) in that palette."""
    im = Image.open(path)
    used = [im.getpixel((x, y)) for y in range(16) for x in range(im.width)]
    outline = next(i for i in used if i != 0)  # the shape's first pixel is its edge
    fill = max({i for i in used if i not in (0, outline)}, key=used.count)
    return hexcolor(pal, fill), hexcolor(pal, outline)


def style(
    img: Image.Image, side_col: list[int], top_col: list[int], ink: str, shadow: str, arrow: tuple[str, str]
) -> dict:
    pal = img.getpalette()
    side, top = runs(side_col), runs(top_col)
    page = side[-1][0]  # the edge ends in the window's fill
    assert top[-1][0] == page, (side, top)
    bands = merge(side[:-1], top[:-1])
    return {
        "bands": [{"color": hexcolor(pal, c), "side": s, "top": t} for c, s, t in bands],
        "page": hexcolor(pal, page),
        "ink": ink,
        "shadow": shadow,
        "arrow": arrow[0],  # the "more text" arrow: fill and outline
        "arrow_outline": arrow[1],
    }


def call_style(pokeemerald: Path, ink: str, shadow: str, arrow: tuple[str, str]) -> dict:
    """The PokéNav's call window (src/match_call.c): its frame is graphics/pokenav/match_call/
    window.png, 8 tiles (top-left corner, top edge, top-right, left edge, right edge, bottom-left,
    bottom edge, bottom-right; DrawMatchCallTextBoxBorder_Internal), and its inside is colour 8
    of that palette (FillWindowPixelBuffer with PIXEL_FILL(8)). At the left of the window the
    PokéNav's icon spins (nav_icon.png): its body's colour and outline. The text has the
    message box's colours."""
    im = Image.open(pokeemerald / "graphics/pokenav/match_call/window.png")
    px, pal = im.load(), im.getpalette()
    side, top = runs([px[3 * 8 + x, 4] for x in range(8)]), runs([px[1 * 8 + 4, y] for y in range(8)])
    icon = Image.open(pokeemerald / "graphics/pokenav/match_call/nav_icon.png")
    ipx, ipal = icon.load(), icon.getpalette()
    used = [ipx[x, y] for y in range(32) for x in range(32)]  # the first of its 8 frames
    clear = max(set(used), key=used.count)  # the background around the icon
    outline = next(i for i in used if i != clear)  # the first pixel in from the top is its edge
    body = max({i for i in used if i not in (clear, outline)}, key=used.count)
    return {
        "bands": [{"color": hexcolor(pal, c), "side": s, "top": t} for c, s, t in merge(side, top)],
        "page": hexcolor(pal, 8),
        "ink": ink,
        "shadow": shadow,
        "arrow": arrow[0],
        "arrow_outline": arrow[1],
        "icon": hexcolor(ipal, body),
        "icon_outline": hexcolor(ipal, outline),
    }


POPUP_THEMES = ["wood", "marble", "stone", "brick", "underwater", "stone2"]  # src/map_name_popup.c MAPPOPUP_THEME_*


def popup_style(gfx: Path, theme: str) -> dict:
    """The map name pop-up's look in a theme (src/map_name_popup.c): a 10x3-tile window whose
    inside is the theme's picture (graphics/map_popup/<theme>.png) in a frame of outline tiles
    (<theme>_outline.png: 12 top-edge tiles, then the left and right edges' 6, then 12 bottom-edge
    tiles, from 0x21D). The palette is the picture's for wood and the outline's for the others
    (sMapPopUp_PaletteTable). The pictures are textures, so this takes their main colours: the
    picture's commonest colour is the page, and each row of the top edge and column of the left
    edge (from the outside in) is its commonest colour, up to the frame's body, which the page
    stands in for. The name is printed in the palette's colours 2 on 3 (FONT_NARROW's fg and
    shadow)."""
    outline, picture = Image.open(gfx / f"{theme}_outline.png"), Image.open(gfx / f"{theme}.png")
    pal = (picture if theme == "wood" else outline).getpalette()
    px = outline.load()
    tile = lambda t: ((t % 10) * 8, (t // 10) * 8)

    def commonest(pixels: list[int]) -> int:
        """The commonest colour, or 0 (transparent) where most of the pixels are."""
        if pixels.count(0) * 2 > len(pixels):
            return 0
        return max((p for p in set(pixels) if p != 0), key=pixels.count)

    top = [commonest([px[tile(t)[0] + x, tile(t)[1] + y] for t in range(1, 11) for x in range(8)]) for y in range(8)]
    side = [commonest([px[tile(t)[0] + x, tile(t)[1] + y] for t in (12, 14, 16) for y in range(8)]) for x in range(8)]
    pixels = list(picture.getdata())
    page = max(set(pixels), key=pixels.count)
    bands = merge(runs(side)[:-1], runs(top)[:-1])  # the last run is the frame's body
    return {
        "bands": [{"color": hexcolor(pal, c), "side": s, "top": t} for c, s, t in bands],
        "page": hexcolor(pal, page),
        "ink": hexcolor(pal, 2),
        "shadow": hexcolor(pal, 3),
        "arrow": hexcolor(pal, 2),
        "arrow_outline": hexcolor(pal, 3),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pokeemerald", type=Path)
    ap.add_argument(
        "-o", "--out", type=Path, default=Path(__file__).resolve().parent.parent / "godot/assets/ui/windows_bpee.json"
    )
    args = ap.parse_args()
    gfx = args.pokeemerald / "graphics/text_window"

    # The message box (gMessageBox_Gfx, 7x2 tiles): tile 4 is the top edge, tile 7 the left
    # edge (src/menu.c WindowFunc_DrawDialogueFrame). Its palette is also the text palette
    # of field messages: 1 fill, 2 dark grey text, 3 its shadow.
    mb = Image.open(gfx / "message_box.png")
    px, pal = mb.load(), mb.getpalette()
    ink, shadow = hexcolor(pal, 2), hexcolor(pal, 3)
    arrow = arrow_colors(args.pokeemerald / "graphics/fonts/down_arrow.png", pal)
    tile = lambda t: ((t % 7) * 8, (t // 7) * 8)
    (tx, ty), (lx, ly) = tile(4), tile(7)
    styles = {
        "message_box": style(
            mb,
            [px[lx + x, ly + 4] for x in range(8)] + [px[tx + 4, ty + 7]],
            [px[tx + 4, ty + y] for y in range(8)],
            ink,
            shadow,
            arrow,
        )
    }

    styles["match_call"] = call_style(args.pokeemerald, ink, shadow, arrow)

    # Frames 1-20 (sWindowFrames): 3x3 tiles, the middle tile is the window's inside.
    for n in range(1, FRAMES + 1):
        im = Image.open(gfx / f"{n}.png")
        px = im.load()
        styles[f"frame_{n}"] = style(
            im, [px[x, 12] for x in range(12)], [px[12, y] for y in range(12)], ink, shadow, arrow
        )

    # the map name pop-up, one style per theme; the snapshot names the theme
    for theme in POPUP_THEMES:
        styles[f"map_popup_{theme}"] = popup_style(args.pokeemerald / "graphics/map_popup", theme)

    out = {
        "_generated": "tools/gen_window_styles.py from pokeemerald graphics/text_window; do not edit",
        "line_px": LINE_PX,
        "dialogue": "message_box",  # a style name, or "frame": the player's FRAME option
        "menus": "frame",
        "calls": "match_call",  # a phone call's window (the PokéNav's)
        "frames": FRAMES,
        "map_popup": "map_popup_",  # the pop-up's style is this plus its theme
        "styles": styles,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=1) + "\n")
    print(f"wrote {args.out}: {len(styles)} styles")


if __name__ == "__main__":
    main()
