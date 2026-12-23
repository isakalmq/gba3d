# For rooms whose light is baked (room.py, "sunlit" in the room file): export(), which gives a
# piece the UVs of the light map, and the palette of Brendan's ground floor, whose own pieces
# share one warm look: honey oak, cream walls, silver metal.
#
# A colour here is what the surface shows in full light: the game multiplies it by the baked
# light and nothing else (assets/lighting/baked.gdshader).
import os

import bpy
import kit
import numpy as np

FLOOR = "#f3bf7c"
FLOOR_SEAM = "#c58747"
WALL = "#fbe5cb"
TRIM = "#b67c50"  # skirting and crown
CAP = "#c39464"  # the top of the walls
OAK = "#c08a4a"  # furniture
OAK_DARK = "#a8713a"
OAK_PALE = "#c79a58"  # door and window frames
SILVER = "#c9cad3"
STEEL = "#b9c0cc"
WHITE = "#fbf9f6"
SLATE = "#5a5a6c"
BRASS = "#e0c08a"


def _to_srgb(a):
    a = np.clip(a, 0, 1)
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055)


def save_image(linear, name):
    """A linear (h, w, 3) image, bottom row first, as a JPEG the GLB embeds; returns its path."""
    h, w, _ = linear.shape
    img = bpy.data.images.new(name, w, h)
    img.pixels = np.concatenate([_to_srgb(linear), np.ones((h, w, 1))], -1).astype(np.float32).ravel()
    path = os.path.join(kit._TMP, name + ".jpg")
    img.filepath_raw = path
    img.file_format = "JPEG"
    img.save(quality=93)
    bpy.data.images.remove(img)
    return path


def noise(h, w, sy, sx, seed):
    """Noise with a unit spread that repeats at its edges, smooth over sy rows and sx columns."""
    f = np.fft.rfft2(np.random.default_rng(seed).standard_normal((h, w)))
    fy, fx = np.fft.fftfreq(h)[:, None], np.fft.rfftfreq(w)[None, :]
    n = np.fft.irfft2(f * np.exp(-2 * np.pi**2 * ((fy * sy) ** 2 + (fx * sx) ** 2)), (h, w))
    return n / n.std()


def grain(h=256, w=256, seed=1, strength=1.0):
    """Painted wood grain along the rows, as a factor around 1 per channel: soft streaks, a few
    finer lines, a little redder where it is darker."""
    g = 0.030 * noise(h, w, 9, 70, seed) + 0.018 * noise(h, w, 1.6, 45, seed + 1)
    lines = np.clip(noise(h, w, 1.1, 60, seed + 2) - 1.5, 0, 1)
    g = strength * (g - 0.05 * lines)
    return 1 + g[..., None] * np.array([0.8, 1.0, 1.25])


_grains = {}


def wood(name, colour, rough=0.45, strength=1.0, tone=1.0):
    """An oak material: the grain tinted to `colour` (times `tone`)."""
    if strength not in _grains:
        _grains[strength] = save_image(0.8 * grain(strength=strength), f"grain{len(_grains) or ''}")
    tex = _grains[strength]
    return kit.material(name, tex=tex, tint=kit.matched_tint(tex, colour, (tone,) * 3), rough=rough)


FADE_EDGE = 0.12


def fade_v(v):
    """Where in a fade() image the point `v` of the way to the dark is: short of the image's
    edges, which run into each other when it is drawn small."""
    return FADE_EDGE + (1 - 2 * FADE_EDGE) * v


def fade(name, colour, to_black=(0.0, 1.0)):
    """A surface that runs into the dark round the room: `colour` at fade_v(0), black at
    fade_v(1)."""
    v = ((np.arange(256) + 0.5) / 256 - FADE_EDGE) / (1 - 2 * FADE_EDGE)
    t = np.clip((v - to_black[0]) / (to_black[1] - to_black[0]), 0, 1)
    k = (1 - t * t * (3 - 2 * t))[:, None, None]
    return kit.material(name, tex=save_image(grain() * np.array(kit.rgb(colour)) * k, name), rough=0.9)


def export(objs, name, out=None, blend=None, flat=(), turns=False, unlit=()):
    """kit.export with the light map's UVs on every object. `flat` names the objects laid out
    from above (floors); `turns` is for a piece that rooms place turned, and `unlit` names
    materials whose light doesn't matter (kit.light_uv)."""
    done = []
    for o in objs:
        ob = kit.join([o], o.name)  # applies the modifiers
        kit.apply_transforms(ob)
        kit.ready_for_light(ob)
        kit.light_uv(ob, flat=ob.name in flat, turns=turns, unlit=unlit)
        done.append(ob)
    return kit.export(done, name, out, blend)
