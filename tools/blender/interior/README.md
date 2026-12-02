# Interior models

Furniture and rooms for the 3D layer, one Blender script per piece, built from code like
the Littleroot house (`../littleroot_house.py`). Each script writes
`godot/assets/interior/<piece>.glb`:

```bash
blender -b --factory-startup -P tools/blender/interior/bed.py            # -> godot/assets/interior/bed.glb
blender -b --factory-startup -P tools/blender/interior/bed.py -- /tmp/out --blend /tmp/bed.blend
blender -b --factory-startup -P tools/blender/interior/preview.py -- godot/assets/interior/bed.glb /tmp/bed \
    --ref crop.png                                                          # renders /tmp/bed/sheet.png
python3 tools/blender/interior/texgen.py tools/blender/interior/textures/bed_sheet.jpg "prompt" --ref crop.png
```

- `kit.py`: shared helpers: materials (with generated textures), boxes, cylinders, lathes,
  extrusions, tubes, bevels, UVs, joining and the GLB export.
- `preview.py`: renders a GLB on a tile grid with the player for scale (the game's camera
  angle, a three-quarter view, elevations) and a contact sheet next to a reference crop.
- `texgen.py`: generates a texture with OpenAI's image API (optionally following reference
  images) and writes the prompt next to it (`textures/<name>.json`), so a texture can be
  regenerated or varied. Generated textures are kept in `textures/`; the GLBs embed them.

## Style

A modern take on the GBA room: the shapes, proportions, colours and telling details of the
sprites (the bed's orange stripes, the clock's blue scalloped rim), built as solid,
polished, slightly toy-like furniture with soft bevels and real materials (wood grain,
fabric, plastic, glass) instead of flat colours or faceted low-poly. Godot runs the
Compatibility (OpenGL) renderer: base colour, normal, roughness, metallic and emission
maps work; avoid refraction and transparency where an opaque glossy material will do.
Budget: a few thousand to ~20k triangles and textures of at most 1024 px per piece.

## Conventions

- 1 Blender unit = 1 map tile = 1 Godot unit, about a metre: the player is 1.5 tall.
- Blender is Z-up; a piece's front faces -Y (south in World3D). The glTF export turns
  that into Y-up with the front towards +Z.
- Floor pieces: origin at the middle of the footprint, at floor level. Wall pieces
  (picture, clock, stairs): origin on the wall's surface (local Y = 0; the piece sticks out
  towards -Y), at floor level, so the piece is modelled at its height on the wall. Pieces
  that stand on another (the PC on the desk): origin at the middle of the base.
- Room shells: origin at the north-west corner of the map at floor level, so map tile
  (c, r) is centred on (c + 0.5, -(r + 0.5)).
- Colours are written in sRGB as the GBA shows them and scaled by `GAME_EXPOSURE` (from
  `littleroot_house.py`) on export, because World3D lights surfaces much brighter than
  their base colour; `preview.py` divides its lights by the same factor.
- Materials are single-sided; meshes are closed or face the camera.

## Brendan's room (LittlerootTown_BrendansHouse_2F)

The map is 9 tiles wide and 8 high. On the GBA, rows 0-1 are the back wall seen face-on,
so in 3D the back wall stands on the line between rows 1 and 2 (Y = -2) and the floor is
rows 2-7. Desk top 0.75 high; the wall is 2.5 high; pictures hang centred at about 1.6.

| Piece | Script | Tiles (column, row) | Origin in the room |
|---|---|---|---|
| room shell: floor, walls | `brendans_room_shell.py` | columns 0-8, rows 2-7 | (0, 0, 0) |
| desk with its notebook | `desk.py` | 0-1, 2 (against the wall) | (1.0, -2 - back, 0) |
| PC | `pc.py` | on the desk over column 0 | (0.5, ..., 0.75) |
| desk chair | `desk_chair.py` | 0, 2 (pushed in at the desk) | (0.5, ~-2.8, 0) |
| framed picture | `picture.py` | on the wall over column 2 | (2.5, -2, 0) |
| game console and pad | `game_console.py` | 3, 2 | (3.5, -2 - back, 0) |
| TV on its stand | `tv.py` | 4, 2 | (4.5, -2 - back, 0) |
| wall clock | `wall_clock.py` | on the wall over column 5 | (5.5, -2, 0) |
| stairs down | `stairs.py` | 7, 1-2 (a doorway in the wall) | (7.5, -2, 0) |
| bed | `bed.py` | 1, 4-5 (head to the north) | (1.5, -5.0, 0) |
| rug | `rug.py` | 4-7, 3-6 | (6.0, -5.0, 0) |

The stairs go down through a 1.4 x 2.0 opening in the back wall, centred on column 7: the
shell leaves the hole, `stairs.py` builds the frame round it and the stairwell behind it.
`brendans_room.py` puts the pieces together and renders the room next to the GBA screen.
