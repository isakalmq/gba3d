"""The GBA3D logo: the boot splash, the start screen and the icon (window, taskbar, browser tab).

  blender -b --factory-startup -P tools/blender/logo/logo.py [-- OUT]      # default: godot/assets/ui/logo

splash.png is the word in two rows of solid pixel letters, rendered on a transparent
background: project.godot has the colour behind it. logo.png is that picture without the empty space
around it, for the start screen (client/src/rom_launcher.cpp). icon.png is the same word drawn on a grid of
16x16 pixels, so that a browser tab shows it pixel for pixel.
"""

from __future__ import annotations

import sys
from math import radians
from pathlib import Path

import bmesh
import bpy
import numpy as np

OUT = Path(__file__).resolve().parents[3] / "godot/assets/ui/logo"

# The splash's letters
BOLD = {
    "G": ("011110", "111111", "110000", "110111", "110011", "111111", "011110"),
    "B": ("111110", "110011", "110011", "111110", "110011", "110011", "111110"),
    "A": ("011110", "111111", "110011", "111111", "111111", "110011", "110011"),
    "3": ("111110", "111111", "000011", "011110", "000011", "111111", "111110"),
    "D": ("111110", "111111", "110011", "110011", "110011", "111111", "111110"),
}
# The icon's, in pixels
LARGE = {
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
}
SMALL = {
    "G": ("111", "100", "101", "101", "111"),
    "B": ("110", "101", "110", "101", "110"),
    "A": ("111", "101", "111", "101", "101"),
}

# Front colours from the top row of a letter to the bottom one, and the sides behind them (sRGB)
GREEN = ("#8CF2B4", "#12A66A")
GOLD = ("#FFE566", "#FF8C1F")
GREEN_SIDE = "#0B5B4B"
GOLD_SIDE = "#A63F1E"
ICON_BACK = ("#26406B", "#16233F")
ICON_SHADOW = "#0A1226"

SPLASH_SIZE = 1024
ICON_SCALE = 16


def srgb(code: str) -> np.ndarray:
    return np.array([int(code[i : i + 2], 16) / 255 for i in (1, 3, 5)])


def blend(ends: tuple[str, str], t: float) -> np.ndarray:
    return srgb(ends[0]) * (1 - t) + srgb(ends[1]) * t


def linear(colour: np.ndarray) -> tuple:
    return (*np.where(colour <= 0.04045, colour / 12.92, ((colour + 0.055) / 1.055) ** 2.4), 1)


def material(name: str, roughness: float) -> tuple[bpy.types.Material, bpy.types.ShaderNode]:
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Roughness"].default_value = roughness
    return mat, shader


def gradient(name: str, colours: tuple[str, str], top: float, bottom: float) -> bpy.types.Material:
    """A material that goes smoothly from one colour at the height `top` to another at `bottom`."""
    mat, shader = material(name, 0.35)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    position = nodes.new("ShaderNodeNewGeometry")
    split = nodes.new("ShaderNodeSeparateXYZ")
    height = nodes.new("ShaderNodeMapRange")
    height.inputs["From Min"].default_value, height.inputs["From Max"].default_value = top, bottom
    ramp = nodes.new("ShaderNodeValToRGB")
    for element, colour in zip(ramp.color_ramp.elements, colours):
        element.color = linear(srgb(colour))
    links.new(position.outputs["Position"], split.inputs[0])
    links.new(split.outputs["Z"], height.inputs["Value"])
    links.new(height.outputs["Result"], ramp.inputs[0])
    links.new(ramp.outputs["Color"], shader.inputs["Base Color"])
    return mat


def letter(
    char: str, left: float, top: float, size: float, depth: tuple[float, float], mats: list[bpy.types.Material]
) -> None:
    """One solid letter: its front and the rounded edge around that in the first material, its sides in the second."""
    cells = {(c, r) for r, row in enumerate(BOLD[char]) for c, filled in enumerate(row) if filled == "1"}
    mesh = bmesh.new()
    corners: dict[tuple, bmesh.types.BMVert] = {}

    def corner(c: int, r: int, back: int) -> bmesh.types.BMVert:
        if (c, r, back) not in corners:
            corners[c, r, back] = mesh.verts.new((left + c * size, depth[back], top - r * size))
        return corners[c, r, back]

    for c, r in sorted(cells):
        around = [(c, r), (c, r + 1), (c + 1, r + 1), (c + 1, r)]
        mesh.faces.new([corner(*p, 0) for p in around])
        for i, step in enumerate(((-1, 0), (0, 1), (1, 0), (0, -1))):
            if (c + step[0], r + step[1]) not in cells:
                a, b = around[i], around[(i + 1) % 4]
                side = mesh.faces.new([corner(*b, 0), corner(*a, 0), corner(*a, 1), corner(*b, 1)])
                side.material_index = 1
    # Only real corners may stay, or the rounding bends the straight edges between them
    bmesh.ops.dissolve_limit(
        mesh, angle_limit=radians(1), verts=mesh.verts[:], edges=mesh.edges[:], delimit={"MATERIAL"}
    )
    rim = [e for e in mesh.edges if len({f.material_index for f in e.link_faces}) == 2]
    bmesh.ops.bevel(mesh, geom=rim, offset=0.12 * size, segments=4, profile=0.5, affect="EDGES", material=0)
    data = bpy.data.meshes.new(char)
    mesh.to_mesh(data)
    mesh.free()
    for mat in mats:
        data.materials.append(mat)
    bpy.context.collection.objects.link(bpy.data.objects.new(char, data))


def word(
    text: str, left: float, top: float, size: float, depth: tuple[float, float], colours: tuple[str, str], side: str
) -> None:
    """A row of letters whose pixels have this size."""
    dark, shader = material(f"{text} side", 0.6)
    shader.inputs["Base Color"].default_value = linear(srgb(side))
    mats = [gradient(text, colours, top, top - 7 * size), dark]
    for i, char in enumerate(text):
        letter(char, left + i * 7 * size, top, size, depth, mats)


def light(name: str, location: tuple, rotation: tuple, energy: float, size: float) -> None:
    data = bpy.data.lights.new(name, "AREA")
    data.energy, data.size = energy, size
    obj = bpy.data.objects.new(name, data)
    obj.location, obj.rotation_euler = location, [radians(a) for a in rotation]
    bpy.context.collection.objects.link(obj)


def render_splash(path: Path) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    # 20 pixels wide over 13 larger ones: both rows are as wide
    word("GBA", -10, 9.4, 1, (0, 2.6), GREEN, GREEN_SIDE)
    word("3D", -10, 1.4, 20 / 13, (-2.2, 2.6), GOLD, GOLD_SIDE)

    light("key", (-12, -22, 20), (50, 0, -28), 5200, 9)
    light("fill", (18, -24, 2), (85, 0, 38), 1500, 14)
    scene = bpy.context.scene
    scene.world = bpy.data.worlds.new("World")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.75, 0.85, 1, 1)
    scene.world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.55

    camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
    camera.data.lens = 56
    camera.location = (-9, -48, 11)
    target = bpy.data.objects.new("Target", None)
    target.location = (0.2, 0, 0)
    scene.collection.objects.link(camera)
    scene.collection.objects.link(target)
    track = camera.constraints.new("TRACK_TO")
    track.target = target
    scene.camera = camera

    scene.render.engine = "CYCLES"
    scene.cycles.samples = 64
    scene.cycles.use_denoising = True
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Standard"
    scene.render.resolution_x = scene.render.resolution_y = SPLASH_SIZE
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def save(art: np.ndarray, path: Path) -> None:
    """Write rows of RGBA pixels, the top one first."""
    height, width = art.shape[:2]
    image = bpy.data.images.new(path.stem, width, height, alpha=True)
    image.pixels = art[::-1].ravel()
    image.filepath_raw = str(path)
    image.file_format = "PNG"
    image.save()


def crop(source: Path, path: Path) -> None:
    image = bpy.data.images.load(str(source))
    art = np.array(image.pixels).reshape(image.size[1], image.size[0], 4)[::-1]
    rows, columns = (np.flatnonzero((art[:, :, 3] > 0.01).any(axis)) for axis in (1, 0))
    save(art[rows[0] : rows[-1] + 1, columns[0] : columns[-1] + 1], path)


def draw_icon(path: Path) -> None:
    n = 16
    art = np.ones((n, n, 4))
    for y in range(n):
        art[y, :, :3] = blend(ICON_BACK, y / (n - 1))
    # rounded corners
    for y, x in ((0, 0), (0, 1), (1, 0)):
        for yy in (y, n - 1 - y):
            for xx in (x, n - 1 - x):
                art[yy, xx, 3] = 0
    glyphs = [(SMALL[c], 2 + 4 * i, 1, GREEN) for i, c in enumerate("GBA")]
    glyphs += [(LARGE[c], 2 + 6 * i, 7, GOLD) for i, c in enumerate("3D")]
    pixels = [
        (top + r, left + c, blend(colours, r / (len(rows) - 1)))
        for rows, left, top, colours in glyphs
        for r, row in enumerate(rows)
        for c, filled in enumerate(row)
        if filled == "1"
    ]
    for y, x, _ in pixels:
        art[y + 1, x + 1, :3] = srgb(ICON_SHADOW)
    for y, x, colour in pixels:
        art[y, x, :3] = colour

    save(art.repeat(ICON_SCALE, 0).repeat(ICON_SCALE, 1), path)


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    out = Path(args[0]).resolve() if args else OUT
    out.mkdir(parents=True, exist_ok=True)
    render_splash(out / "splash.png")
    crop(out / "splash.png", out / "logo.png")
    draw_icon(out / "icon.png")


main()
