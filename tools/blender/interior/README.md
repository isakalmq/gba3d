# Interior models

Furniture and rooms for the 3D layer, built from code in Blender like the Littleroot house
(`../littleroot_house.py`). Nothing here is used by the game at run time: the game only
loads the GLBs the scripts write to `godot/assets/interior/`.

To model a new location from a screenshot, use the workflow in
`.claude/skills/model-location/SKILL.md` (`/model-location` in Claude Code). Outdoor models
(trees, flowers, signs, Littleroot's lab) live in `../overworld/` and share this tooling;
see its README.

```
kit.py        shared helpers: materials (with generated textures), boxes, cylinders, lathes,
              extrusions, tubes, bevels, UVs, joining and the GLB export
preview.py    renders one GLB for review: the game's camera, a three-quarter view and
              elevations, on a tile grid with the player for scale, next to a reference crop
texgen.py     generates a texture with OpenAI's image API, optionally following reference
              images, and writes the prompt beside it (textures/<name>.json)
room.py       puts a room together from a room file and renders it next to the GBA screen
pieces/       one script per model, each writing godot/assets/interior/<piece>.glb; pieces
              are shared between rooms, so check here before modelling something new
rooms/        one file per map: its size and where each piece stands
textures/     generated textures and their prompts; the GLBs embed them
```

```bash
blender -b --factory-startup -P tools/blender/interior/pieces/bed.py            # -> godot/assets/interior/bed.glb
blender -b --factory-startup -P tools/blender/interior/pieces/bed.py -- /tmp/out --blend /tmp/bed.blend
blender -b --factory-startup -P tools/blender/interior/preview.py -- godot/assets/interior/bed.glb /tmp/bed \
    --ref crop.png [--wall] [--views game,hero,front,top,side]               # -> /tmp/bed/sheet.png
    # outdoor models: --outdoor (grass, sun and sky); any piece: --grid X,Y (a tile's centre), --no-player
blender -b --factory-startup -P tools/blender/interior/room.py -- tools/blender/interior/rooms/brendans_house_2f.json \
    /tmp/room --ref screenshot.png [--views game,hero,top] [--percent 50]   # -> /tmp/room/sheet.png
python3 tools/blender/interior/texgen.py tools/blender/interior/textures/bed_sheet.jpg "prompt" --ref crop.png
```

## Style

A modern take on the GBA room: the shapes, proportions, colours and telling details of the
sprites (the bed's orange stripes, the clock's blue scalloped rim), built as solid,
polished, slightly toy-like furniture with soft bevels and real materials (wood grain,
fabric, plastic, glass) instead of flat colours or faceted low-poly. Real products (a
GameCube, a CRT) follow photos of the real thing, without logos or text; CRT screens are
4:3. Godot runs the Compatibility (OpenGL) renderer: base colour, normal, roughness,
metallic and emission maps work; avoid refraction and transparency where an opaque glossy
material will do.

## Budget

World3D's camera always frames 15 x 10 tiles, so at 1080p a tile is about 110 pixels
across. Detail beyond that never shows, and only costs memory and download size.

| Piece | Triangles | Textures |
|---|---|---|
| small prop (clock, PC, console, chair, picture) | 2-5k, at most ~10k | 512 px |
| large piece (bed, desk, TV on its stand, stairs) | at most ~10k | 512-1024 px |
| room shell, rug | at most ~5k | 1024 px |

A whole room should stay under about 100k triangles and 100 draw surfaces (one per mesh
and material). `kit.export` prints each piece's triangles and materials. Fewer curve
segments and bevel segments are the cheapest saving.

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
  their base colour; `preview.py` and `room.py` divide their lights by the same factor.
- Materials are single-sided; meshes are closed or face the camera.
- Change the script, not the exported GLB.

## Rooms

A room file (`rooms/<map>.json`) gives the map's size in tiles, the map's name as the
bridge has it (`game_map`), the Y of the back wall's face, the tile the player stands on
for the game view and each piece with its position (`"at": [x, y, z]`, `y: null` to push
it back against the wall, `y: "wall"` for a piece hung on or set into the wall) and turn about Z.

To put a room in the game, write its placements for Godot, then import:

```bash
blender -b --factory-startup -P tools/blender/interior/room.py -- tools/blender/interior/rooms/brendans_house_2f.json \
    /tmp/room --views none --game      # -> godot/assets/interior/rooms/LITTLEROOT_TOWN_BRENDANS_HOUSE_2F.json
make godot GODOT=godot
```

`World3D` then draws that map with its furniture instead of tile boxes (see
`docs/godot-client.md`, "Rooms").

A room file with `"outdoor": true` is a review scene only: `room.py` stands it on grass, lit
by World3D's sun and a sky, and writes no `--game` file, because the game places outdoor
models itself from the map. Pieces from other folders are named by their path under
`godot/assets` (`overworld/tree`, `littleroot/birch_lab`); `"show_player": false` leaves out
the player, for a screenshot taken while the player is hidden in a doorway.
`rooms/littleroot_town.json` is the lab's surroundings (see `../overworld/README.md`). Run `--game` again whenever a piece's size changes,
because pieces against the wall are placed by their depth.

### Brendan's room (LittlerootTown_BrendansHouse_2F)

The map is 9 tiles wide and 8 high. On the GBA, rows 0-1 are the back wall seen face-on,
so in 3D the back wall stands at the back and the floor is rows 2-7. The wall stands half
a tile into row 1 (Y = -1.5), not on the row's edge: the 3D player is a solid figure, and
seen from the game camera a player walking in row 3 overlapped the furniture against a wall
at Y = -2 (the GBA simply draws the player over it). Do the same in other rooms. Desk top 0.75 high; the wall is 2.5 high; pictures hang centred at about 1.6.

| Piece | Script | Tiles (column, row) | Origin in the room |
|---|---|---|---|
| room shell: floor, walls | `brendans_room_shell.py` | columns 0-8, rows 2-7 | (0, 0, 0) |
| desk with its notebook | `desk.py` | 0-1, 2 (against the wall) | (1.0, wall - back, 0) |
| PC | `pc.py` | on the desk over column 0 | (0.5, ..., 0.75) |
| desk chair | `desk_chair.py` | 0, 2 (side-on, facing east) | (0.5, -2.25, 0) |
| framed map of Hoenn | `picture.py` | on the wall over column 2 | (2.5, wall, 0) |
| GameCube and pad | `game_console.py` | 3, 2 | (3.5, wall - back, 0) |
| TV on its stand | `tv.py` | 4, 2 | (4.5, wall - back, 0) |
| wall clock | `wall_clock.py` | on the wall over column 5 | (5.5, wall, 0) |
| stairs down | `stairs.py` | 7, 1-2 (a doorway in the wall) | (7.5, wall, 0) |
| bed | `bed.py` | 1, 4-5 (head to the north) | (1.5, -5.0, 0) |
| rug | `rug.py` | 4-7, 3-6 | (6.0, -5.0, 0) |

The floor is two boards per tile, each running unbroken from wall to wall with a brown
seam under it. The stairs go down through a 1.4 x 2.0 opening in the back wall, centred on
column 7: the shell leaves the hole, `stairs.py` builds the frame round it and the
stairwell behind it.
