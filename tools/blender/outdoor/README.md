# Outdoor models

Pieces of the outdoor world that the 3D layer builds from what the bridge finds on the
map, made from code in Blender like the interior pieces (and using their kit,
`../interior/kit.py`). The game only loads the GLBs the scripts write to
`godot/assets/outdoor/`.

```
ledges.py     the ledge kit: one mesh per LedgeShape (bridge/Ledges.cs) in ledges.glb
preview.py    lays the kit out like World3D does (Route 101, its corners up close, or every
              piece) and renders it for review next to a reference picture
```

```bash
blender -b --factory-startup -P tools/blender/outdoor/ledges.py                 # -> godot/assets/outdoor/ledges.glb
blender -b --factory-startup -P tools/blender/outdoor/ledges.py -- /tmp/out --blend /tmp/ledges.blend
blender -b --factory-startup -P tools/blender/outdoor/preview.py -- /tmp/ledges \
    --layout route101|corners|kit [--ref route101.png] [--views game,close,hero]   # -> /tmp/ledges/sheet.png
make godot GODOT=godot                                                           # re-import
```

## The ledge kit

Each piece is the same cross-section (`PROFILE` in `ledges.py`) swept along the tile's
ridge line, so the pieces join into a ledge of any length and shape. They are modelled
dropping south and turned by World3D. The cross-section has four parts, each with its own
material:

- a grassy back slope on the high side, World3D's ground colour, with normals pointing
  straight up so it lights like the flat ground and runs into it without a line;
- the rock's top (lighter) and its face (darker), both from `rock_cliff.jpg`, a generated
  tileable texture in `../interior/textures/` (its prompt is beside it), tinted towards
  the GBA's mauve;
- the shadow on the ground at the foot of the face: black, fading out through its alpha.
  It is alpha blended, so it darkens whatever ground it lies on, and where two pieces'
  shadows overlap around a corner they darken together instead of fighting over which is
  in front.

The rock's bumps (`lumps`) repeat every third of a tile and the texture every tile. Each
piece holds whole repeats of both, stretched a little to fit (the inner corner's short
bend most), so they carry on from piece to piece. Where a piece's ridge leaves the tile it
gets a cross-section face, which hides inside the neighbour's ridge. The corners bend
with a quarter-tile radius. Inside the bend the shadow is cut off at the bend's centre, so
it doesn't fold over itself.

The kit (six pieces) is about 6,700 triangles in all (370 KiB), with one 512 px rock
texture, its derived normal map and a 4x64 px shadow gradient.
`godot/assets/outdoor/ledges.glb.import` turns off Godot's automatic LODs for it:
simplifying the thin shadow strip punches holes in it.
