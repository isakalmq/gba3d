# Interior models

Furniture and rooms for the 3D layer, built from code in Blender like the Littleroot house
(`../littleroot_house.py`). Nothing here is used by the game at run time: the game only
loads the GLBs the scripts write to `godot/assets/interior/`.

To model a new location from a screenshot, use the workflow in
[model-location](../../../.claude/skills/model-location/SKILL.md) (`/model-location` in Claude Code). Outdoor models
(trees, flowers, signs, Littleroot's lab) live in `../overworld/` and share this tooling;
see its README.

```
kit.py        shared helpers: materials (with generated textures), boxes, cylinders, lathes,
              extrusions, tubes, bevels, UVs, joining and the GLB export
clump.py      round balls that melt into each other (tree crowns)
plants.py     thick leaves in whorls, balls, stems and flowers, for the berry trees
skin.py       balls and limbs melted into one painted skin, for the Pokémon
preview.py    renders one GLB for review: the game's camera, a three-quarter view and
              elevations, on a tile grid with the player for scale, next to a reference crop
texgen.py     generates a texture with an image model (Muse Image 2), optionally following reference
              images, and writes the prompt beside it (textures/<name>.json)
sunlit.py     the palette, wood and export of the sunlit rooms' pieces (see "Sunlit rooms")
room.py       puts a room together from a room file and renders it next to the GBA screen
build.sh      rebuilds every piece (or the ones named) and all their variants
pieces/       one script per model, each writing godot/assets/interior/<piece>.glb; pieces
              are shared between rooms, so check here before modelling something new.
              A script can build variants (kit.variant): May's bed is bed.py with
              --variant bed_may, the lab's desks are desk.py's lab_desk and lab_side_desk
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
    # (--views map: the game camera's angle pulled back to frame a map bigger than the screen)
# Optional for visible patterns or artwork
python3 tools/blender/interior/texgen.py tools/blender/interior/textures/bed_sheet.jpg "prompt" --ref crop.png
blender -b --factory-startup -P tools/blender/interior/pieces/bed.py -- --variant list       # -> variants: bed bed_may
blender -b --factory-startup -P tools/blender/interior/pieces/bed.py -- --variant bed_may    # -> bed_may.glb
tools/blender/interior/build.sh [bed desk ...]                                               # everything, every variant
```

## Style

Carry the [architectural style](../overworld/README.md#architectural-style) indoors.
Keep the sprite's proportions, colours and identifying details, such as the bed's
orange stripes or the clock's scalloped rim. Use soft bevels and mostly solid
colours. Vary roughness to distinguish wood, plastic and glass. Add restrained
textures only where they help the player recognise a pattern or artwork at
gameplay zoom. Let the lighting cast shadows.

Real products (a
GameCube, a CRT) follow photos of the real thing, without logos or text; CRT screens are
4:3. Godot runs the Compatibility (OpenGL) renderer: base colour, normal, roughness,
metallic and emission maps work; avoid refraction and transparency where an opaque glossy
material will do.

## Budget

At default zoom the camera frames 15 x 10 tiles, so at 1080p a tile is about 110 pixels
across. Detail beyond that never shows, and only costs memory and download size.

| Piece | Triangles | Textures |
|---|---|---|
| small prop (clock, PC, console, chair, picture) | 2-5k, at most ~10k | 512 px |
| large piece (bed, desk, TV on its stand, stairs) | at most ~10k | 512-1024 px |
| room shell, rug | at most ~5k | 1024 px |

A whole room should stay under about 100k triangles and 100 draw surfaces (one per mesh
and material). `kit.export` prints each piece's triangles and materials. Fewer curve
segments and bevel segments are the cheapest saving. Draw surfaces add up fastest in rooms
full of small props, one per colour: give a prop's plain colours one `kit.Palette` (a
tiny image with a cell per colour, each part's UVs on its colour's cell), as the lab's
bookshelves, books and boxes do, and keep separate materials for what needs its own
roughness (glass, a glossy dome) or a texture.

## Conventions

- 1 Blender unit = 1 map tile = 1 Godot unit, about a metre: the player is 1.5 tall.
- Blender is Z-up; a piece's front faces -Y (south in WorldView3D). The glTF export turns
  that into Y-up with the front towards +Z.
- Floor pieces: origin at the middle of the footprint, at floor level. Wall pieces
  (picture, clock, stairs): origin on the wall's surface (local Y = 0; the piece sticks out
  towards -Y), at floor level, so the piece is modelled at its height on the wall. Pieces
  that stand on another (the PC on the desk): origin at the middle of the base.
- Room shells: origin at the north-west corner of the map at floor level, so map tile
  (c, r) is centred on (c + 0.5, -(r + 0.5)).
- Colours are written in sRGB as the GBA shows them and scaled by `GAME_EXPOSURE` (from
  `littleroot_house.py`) on export, because WorldView3D lights surfaces much brighter than
  their base colour; `preview.py` and `room.py` divide their lights by the same factor.
- Materials are single-sided; meshes are closed or face the camera.
- Change the script, not the exported GLB.

## Rooms

A room file (`rooms/<map>.json`) gives the map's size in tiles, the map's name as the
bridge has it (`game_map`), the Y of the back wall's face, the tile the player stands on
for the game view and each piece with its position (`"at": [x, y, z]`, `y: null` to push
it back against the wall, `y: "wall"` for a piece hung on or set into the wall), its turn
about Z and, optionally, a uniform `scale` (for a shared piece that one room wants bigger:
the lab's chairs, plants and book piles fill their tiles as the sprites do).

### Interaction tiles

Be extra careful with any object the player can interact with. The game decides what
happens by tile, not by what is drawn, so the 3D model has to stand on the same tile as
the event or the player presses A at a book that is a tile away.

- Before placing anything, read the map in the pokeemerald decomp:
  - `data/maps/<Map>/map.json`: `bg_events` (signs, PCs, books, bookshelves, machines,
    hidden items), `object_events` (people, item balls) and `coord_events` (step
    triggers). Each has an `x`, `y` tile.
  - `data/layouts/<Layout>/map.bin`: collision per tile, `(value >> 10) & 3`, nonzero is
    blocked.
  - The tiles' behaviours (the metatile's attributes in its tileset). Many interactions
    are behaviours, not events: in the houses the TVs (`MB_TELEVISION`), the Hoenn map
    (`MB_REGION_MAP`) and the stairs have no `bg_events` at all.
- Centre the part of the piece that shows the interaction on its event tile: the book
  you read, the PC screen, the machine. A piece spanning two tiles (the lab's desks)
  carries its interactive item off-centre, on the event tile; decoration stays off
  neighbouring event tiles so it isn't mistaken for the thing you interact with.
- Write the tiles into the room file: an `interactions` note listing every event and its
  tile, and a `note` on each placement that shows one (see `rooms/birchs_lab.json`).
- Floor pieces go on blocked tiles and walkable tiles stay clear.
- Check it all with `tilecheck.py` after `room.py --game`:
  `python3 tools/blender/interior/tilecheck.py tools/blender/interior/rooms/<room>.json --fetch`.
  It reads the events, collision and behaviours from the decomp (a checkout given by
  `--decomp` or `$POKEEMERALD`, or files `--fetch` downloads into a cache) and lists each
  interaction tile with the pieces on it, floor pieces on walkable tiles and blocked tiles
  with nothing on them. An interaction tile with nothing on it is a bug; the others are
  for judgement (chairs, rugs and mats stand on walkable tiles).
- Mind the GBA's 3/4 view: a sprite's top is drawn a row above the tile it stands on,
  and a whole-map capture with a grid can be offset by a tile. Trust the decomp's numbers
  over the picture, and check the top (`map`) view against them.

### Filling the tiles

The GBA draws every object's top and front to fill its tiles. From the game camera (60
degrees down) a piece's height shows at half its size, so pieces modelled at true scale
cover about half the screen area their sprites do and a room looks empty. Make pieces fill
their footprint: closed fronts instead of open legs where the sprite shows them (the lab
desks' deep apron and drawer unit), boxes and cabinets nearly a tile across, shelves a
little taller than the player.

### Floor shading

The GBA draws shadows into its floor tiles: grey bands along the walls and under the
furniture. Godot's Compatibility renderer has no ambient occlusion, so `room.py` bakes it (for rooms that
aren't sunlit, see below):
ambient occlusion on the floor from everything placed (Cycles), softened and boosted so it
reaches out about as far as the GBA's bands (about 0.85 of the floor's brightness by a
wall, as on the GBA), with faint mottling and a few scuffs so the tile textures don't
repeat cleanly. It is 32 px per tile, greyscale, and multiplied over the floor:
`WorldView3D` draws it as an unshaded multiply quad just above the floor (`floor_shade` in the
game room file), and the renders here lay it over the floor the same way. `--game` writes
it as `godot/assets/interior/rooms/<game_map>_floor.png`; `--no-shade` skips it. The
tuning is at the top of the bake in `room.py` (`SHADE_*`).

### Sunlit rooms

Brendan's ground floor and the shared layouts (both Pokémon Center floors, the Mart, HOUSE1 and
HOUSE2) have all their light baked instead: the sun over the west wall, the patches it throws
through the windows, the colour that bounces between the surfaces and the dark where they meet.
A room file asks for it with `"sunlit": {}`. The settings, all optional:

| Setting | What it is | Default |
|---|---|---|
| `sun` | the way the sun shines, `[x, y, z]` | `[0.42, 0.13, -0.9]` |
| `sun_energy` | its strength | 1.9 |
| `sky` | the light from everywhere else | 0.42 |
| `warmth` | how golden both are: 0 is white (the shops are cooler), 2 golden | 1 |
| `windows` | the strength of the windows' light; less where curtains hang in it | 1 |

- **Pieces** are any whose script ends in `sunlit.export` instead of `kit.export`. It adds a
  second UV layer with a place for every face, moves faces of two parts that share a plane
  0.002 apart (each would keep the light off the other and come out black) and turns leaves and
  curtains towards the camera. Colours are what a surface shows in full light. A piece that
  rooms place turned needs `turns=True`, or its back stays unlit; materials whose light doesn't
  matter (the black behind the walls) can be named in `unlit` to save room.
- **The palette** in `sunlit.py` (honey oak, cream, silver, painted grain) is the look of
  Brendan's ground floor. Other rooms keep the sprites' colours.
- **The bake** (`bake_light` in `room.py`, part of `--game`) puts every placement into one image,
  `godot/assets/interior/rooms/<game_map>_light.webp`, 64 texels a tile, and writes each
  placement's rectangle into the game room file. The windows' light comes from the pieces named
  `window*`. It takes two to four minutes on four cores; `--light-samples 16` makes a draft.
- **The game** multiplies the paint by that light (`godot/assets/lighting/baked.gdshaderinc`) and
  adds the people's shadows, which fall the way the baked ones do. Nothing is lit twice, so
  what the bake shows is what the player sees.
- Bake again whenever a piece, a place or a light changes. The light image's `.import` is
  committed: it keeps the image at its full size. For a new room, copy the `[params]` of another
  room's, or Godot shrinks the image to 256 px.

To put a room in the game, write its placements for Godot, then import:

```bash
blender -b --factory-startup -P tools/blender/interior/room.py -- tools/blender/interior/rooms/brendans_house_2f.json \
    /tmp/room --views none --game      # -> godot/assets/interior/rooms/LITTLEROOT_TOWN_BRENDANS_HOUSE_2F.json
make godot GODOT=godot
```

`WorldView3D` then draws that map with its furniture instead of tile boxes (see
`docs/godot-client.md`, "Rooms"). Run `--game` again whenever a piece's size or place
changes, because pieces against the wall are placed by their depth and the floor shading
is baked from the pieces.

A room file with `"outdoor": true` is a review scene only: `room.py` stands it on grass, lit
by WorldView3D's sun and a sky, and writes no `--game` file, because the game places outdoor
models itself from the map. Pieces from other folders are named by their path under
`godot/assets` (`overworld/tree`, `littleroot/birch_lab`); `"show_player": false` leaves out
the player, for a screenshot taken while the player is hidden in a doorway.
`rooms/littleroot_town.json` is the lab's surroundings (see `../overworld/README.md`).

### Brendan's room (LittlerootTown_BrendansHouse_2F)

The map is 9 tiles wide and 8 high. On the GBA, rows 0-1 are the back wall seen face-on,
so in 3D the back wall stands at the back and the floor is rows 2-7. Row 1 is blocked and
row 2 walkable, so the wall stands at Y = -1.1: the deepest pieces against it (the TV and
the GameCube) then end on row 2's edge, and the 3D player, a solid figure, walks along
them without overlapping them (the GBA simply draws the player over the furniture). In
other rooms, put the wall where the furniture against it ends on the edge of the first
walkable row (`tilecheck.py` shows both mistakes). Desk top 0.75 high; the wall is 2.5 high; pictures hang centred at about 1.6.

| Piece | Script | Tiles (column, row) | Origin in the room |
|---|---|---|---|
| room shell: floor, walls | `house_shell.py` (`brendans_room_shell`) | columns 0-8, rows 2-7 | (0, 0, 0) |
| desk with its notebook | `desk.py` | 0-1, 2 (against the wall) | (1.0, wall - back, 0) |
| PC | `pc.py` | on the desk over column 0 | (0.5, ..., 0.75) |
| desk chair | `desk_chair.py` | 0, 2 (side-on, facing east) | (0.5, -2.1, 0) |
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

The shells of all five rooms come from `house_shell.py`, one variant per room: its size,
its back wall (one or more runs, each at its own Y) and the stair openings in it, and the
floor (boards or tiles).

### The Littleroot houses' ground floors (LittlerootTown_BrendansHouse_1F, MaysHouse_1F)

11 x 9 tiles. Over the kitchen (columns 0-6) the back wall is rows 0-1 and row 2 is blocked
too, so the wall stands at Y = -2.0 and the fridge, counter and cabinet reach into row 2; over the
stairs (columns 7-10) the sprite's wall comes a row further forward, so the shell's wall
steps to Y = -2.5 there, with a return wall between, and `room.py` puts each piece against
the wall at its own X (`"back"` in the room file). May's is Brendan's mirrored
(x' = 11 - x), with her yellow tablecloth and pink rug.

The table has May's pieces. Brendan's stand in the same places, but his room is a sunlit one
with pieces of its own: `sunlit_shell.py`, `fridge.py` (`fridge_silver`), `kitchen_counter_oak.py`,
`dish_cabinet_oak.py`, `window_sunlit.py`, `stairs_oak.py`, `sideboard_white.py`, `tv_silver.py`,
`dining_table.py` (`dining_table_oak`) and `dining_chair_oak.py`. The rug and the exit mat are the
table's.

| Piece | Script | Brendan's: tiles (column, row) | Origin |
|---|---|---|---|
| room shell | `house_shell.py` (`brendans_house_1f_shell`, `mays_house_1f_shell`) | | (0, 0, 0) |
| fridge | `fridge.py` | 0, 1-2 | (0.5, wall - back, 0) |
| kitchen counter: sink and hotplate | `kitchen_counter.py` | 1-2, 2 | (2.0, wall - back, 0) |
| glass-fronted dish cabinet | `dish_cabinet.py` | 3-4, 1-2 (off the grid) | (3.77, wall - back, 0) |
| windows | `window.py` | on the wall over 2, 5 and 6 | (2.47 / 5.47 / 6.47, wall, 0) |
| stairs up | `stairs.py` (`stairs_up`) | 8, 1-2 | (8.5, wall, 0) |
| low white cabinet | `low_cabinet.py` | 2-3, 4 | (3.0, -4.5, 0) |
| TV on its stand | `tv.py` | 4, 4 (the TV tile) | (4.5, -4.5, 0) |
| rug | `rug.py` (`rug_house_blue`, May's `rug_house_pink`) | 1-6, 6-8 | (4.0, -7.25, 0) |
| dining table and cloth | `dining_table.py` (`dining_table_pink`, May's `_yellow`) | 3-4, 6-7 | (4.0, -7.05, 0) |
| four chairs | `desk_chair.py` (`dining_chair`) | 2 and 5, rows 6-7, facing the table | (2.5 / 5.5, -6.5 / -7.5, 0) |
| exit mat | `rug.py` (`door_mat`) | 8-9, 8 | (9.0, -8.5, 0) |

### May's room (LittlerootTown_MaysHouse_2F)

Brendan's room mirrored (x' = 9 - x): the same layout and shell (`mays_room_shell`), with
her variants: `wall_clock_pink`, `game_console_orange`, `bed_may` (lavender stripes),
`desk_may` (the desk mirrored, the notebook on the left), `desk_chair_purple` and
`rug_pink`; the TV, PC, picture and stairs are Brendan's.

### Professor Birch's lab (LittlerootTown_ProfessorBirchsLab)

13 x 13 tiles; the back wall is rows 0-1 and the floor is beige tiles, two per
tile each way. The screenshot is the whole map (240 x 224). The wall stands at Y = -1.1, not
-1.5 as in the houses, so the 0.85-deep back desks stay on row 1, which the map blocks, and
row 2 stays walkable. Every placement below was checked against the map's collision and
event tiles with `tilecheck.py`.

| Piece | Script | Tiles (column, row) | Origin |
|---|---|---|---|
| room shell | `house_shell.py` (`birchs_lab_shell`) | | (0, 0, 0) |
| bookshelf | `bookshelf.py` | 0-1, 1 | (1.0, wall - back, 0) |
| two double-sided bookshelves, a box on each | `bookshelf.py` (`bookshelf_double`), `cardboard_box.py` | 0-1 and 2-3, 6-7 | (1.0 / 3.0, -7.0, 0) |
| desk with the PC | `desk.py` (`lab_desk`), `pc.py` | 3-4, 1 | (4.0, wall - back, 0) |
| desks with papers and books (a red book lying flat; a red book askew and a stack of blue ones) | `desk.py` (`lab_desk`), `books.py` (`desk_papers`, `desk_books`) | 6-7 and 8-9, 1 (the readable books on 7 and 8) | (7.0 / 9.0, wall - back, 0) |
| notes on the wall | `wall_notes.py` | on the wall over 7-8 | (8.0, wall, 0) |
| piles of books | `books.py` (`book_pile`, `book_pile_tall`, `book_pile_low`, `book_pile_askew`; scale 1.15) | 11-12, 2-3 and 0, 10-11 | |
| cardboard boxes | `cardboard_box.py` (`cardboard_box`, `cardboard_box_low` stacked 0.42 apart) | 0, 2-3; 9-10, 4; 12, 11 | |
| the red-domed machine | `lab_machine.py` | 10-11, 6-7 | (11.0, -7.0, 0) |
| equipment cabinets | `lab_equipment.py` | 12, 7 | (12.5, -7.5, 0) |
| side desks with a PC (turned to the chair) and a mug | `desk.py` (`lab_side_desk`), `pc.py`, `mug.py` | 1 and 11, 9-11 (the PCs on 9-10) | (1.5 / 11.5, -10.5, 0) |
| chairs | `desk_chair.py` (`dining_chair`, scale 1.2) | 4, 3; 2, 10; 10, 10 | |
| potted plants | `potted_plant.py` (scale 1.25) | 2, 2; 12, 9; 3, 12 | |
| exit mat | `rug.py` (`door_mat_red`) | 6-7, 12 | (7.0, -12.5, 0) |

Not certain from the sprites: what the blue-topped piles are (modelled as books), what the
two white units by the machine are (modelled as lab equipment), and the ground floor's
white box beside the TV (modelled as a low cabinet).

### The Pokémon Center (LAYOUT_POKEMON_CENTER_1F: Oldale's and 14 other towns')

14 x 9 tiles, the same layout in every town but Lavaridge, so `rooms/pokemon_center_1f.json`
has Oldale's `game_map` and the others in `also_maps`: `room.py --game` writes the same
placements for each. The back wall is rows 0-1 (Y = -1.5). The GBA cuts the room's four
corners off diagonally; the shell keeps them square.

| Piece | Script | Tiles (column, row) | Origin |
|---|---|---|---|
| room shell: orange panelled walls, the dotted floor with its Poké Ball | `house_shell.py` (`pokemon_center_1f_shell`) | | (0, 0, 0) |
| potted plant | `potted_plant.py` (scale 1.25) | 1, 1 | (1.5, wall - back, 0) |
| magazine shelf | `bookshelf.py` (scale 0.85) | 2-3, 1 | (3.0, wall - back, 0) |
| counter, two Poké Balls and a pad on it | `pc_counter.py` | 4-9, 1-3 (a U against the wall) | (7.0, wall - back, 0) |
| healing machine | `healing_machine.py` | 5-6, 1-2, behind the counter | (6.0, wall - back, 0) |
| cabinet with an orange cross | `first_aid_cabinet.py` | 8, 1-2, behind the counter | (8.5, wall - back, 0) |
| wall monitor | `wall_monitor.py` | on the wall over 7-8 | (7.75, wall, 0) |
| Storage System PC | `pc_terminal.py` | 10, 1-2 | (10.5, wall - back, 0) |
| map of Hoenn | `picture.py` (scale 1.7, lowered 0.85) | on the wall over 11-12 | (12.0, wall, -0.85) |
| stools | `stool.py` (`stool_pink`, `stool_yellow`) | 1 and 2, 3; 10, 6-7; 11 and 12, 8 | |
| glass table | `glass_table.py` | 11-12, 6-7 | (12.0, -7.0, 0) |
| escalator up | `escalator.py` | 0-1, 5-7, out of the west wall | (0.95, -6.3, 0) |
| exit mat | `rug.py` (`door_mat_orange`) | 6-7, 8 | (7.0, -8.5, 0) |

Everything is flat colours except the floor (a texture `house_shell.py` draws from the
layout's cells) and the reused shelf, plant and picture: no images were generated for it.
What the white box with the orange cross behind the counter is isn't certain (modelled as
a cabinet on a grey base with a keypad).

### The Poké Mart (LAYOUT_MART: Oldale's and 12 other maps')

11 x 8 tiles; `rooms/mart.json` has Oldale's `game_map` and the others in `also_maps`. The
back wall is rows 0-1 (Y = -1.5); the GBA's cut-off corners are square here too.

| Piece | Script | Tiles (column, row) | Origin |
|---|---|---|---|
| room shell: white walls, teal and orange bands, green octagon tiles | `house_shell.py` (`mart_shell`) | | (0, 0, 0) |
| wall clock | `wall_clock.py` | on the wall over 1 | (1.5, wall, 0) |
| drinks fridge, three glass doors | `drinks_fridge.py` | 3-5, 1 | (4.5, wall - back, 0) |
| low shelves against the wall | `mart_shelf.py` (`mart_shelf_wall`) | 6-7 and 8-9, 1 | (7.0 / 9.0, wall - back, 0) |
| potted plant | `potted_plant.py` (scale 1.25) | 10, 2-3 | (10.5, -3.4, 0) |
| glass counter (an L) with the till | `mart_counter.py` | 0-1, 4 and 2, 2-4 | the L's corner, (2.5, -4.5, 0) |
| free-standing shelves | `mart_shelf.py` (`mart_shelf_gondola`) | 6, 7 and 10, rows 4-6 | (6.5 / 7.5 / 10.5, -5.5, 0) |
| exit mat | `rug.py` (`door_mat_mart`) | 3-4, 7 | (4.0, -7.5, 0) |

All flat colours (the floor is a texture `house_shell.py` draws); no images generated.
Glass is opaque in the Compatibility renderer, so the goods in the cases are drawn on their
glass, and the fridge's bottles stand in front of a pale blue back instead of behind doors.

### The shared houses (LAYOUT_HOUSE1, LAYOUT_HOUSE2: Oldale's two and 19 others)

The Littleroot houses' boards and walls (`house_shell.py` `house1_shell`, 10 x 9, and
`house2_shell`, 11 x 8), back wall at Y = -1.1 (row 2 is walkable, as in the bedrooms); `rooms/house1.json` and `rooms/house2.json`
carry Oldale's `game_map` and the other maps with each layout in `also_maps`.

| Piece | Script | HOUSE1 tiles | HOUSE2 tiles |
|---|---|---|---|
| display cabinet: rust-red case, glass doors over olive drawers | `dish_cabinet.py` (`display_cabinet`) | 0-1, 1 | 0-1, 1 |
| chest of drawers, three small over two rows of two | `chest_of_drawers.py` | 2-3, 1 | |
| TV on a taller cabinet | `tv.py` (`tv_tall`) | | 2, 1 |
| window with a yellow valance / with peach curtains and a sheer | `window.py` (`window_valance` / `window_curtains`) | on the wall over 5 | on the wall over 5 |
| kitchen chest, grey drawer fronts | `chest_of_drawers.py` (`chest_of_drawers_low`) | | 7, 1 |
| kitchen counter, fridge | `kitchen_counter.py`, `fridge.py` | | 8-9 and 10, 1 |
| peach rug, rounded corners | `rug.py` (`rug_house_orange`) | 1-7, 3-6 | |
| table, no cloth | `dining_table.py` (`dining_table_bare`) | 2-3, 4-5 (a mug on it) | 5-6, 4-5 |
| red chairs (scale 1.2) | `desk_chair.py` (`dining_chair_red`) | 4, rows 4-5 | 4 and 7, rows 4-5 |
| potted trees (scale 0.95) | `potted_tree.py` | 8 and 9, 2; 9, 8 | 0 and 10, 7 |
| exit mat | `rug.py` (`door_mat`) | 3-4, 8 | 3-4, 7 |

The display cabinet, the TV and the tall chest of drawers are all 1.62 tall: the sprites
draw them the same height. The kitchen chest (1.2) sits between them and the counter, as in
the sprite. The potted tree follows the user's reference photo (a white pot, a crown of
rosettes of small clay-like leaves, strings of leaves at its sides), its crown raised so the game camera sees the stem under it, as the sprite shows it.

### The Pokémon Center's first floor (LAYOUT_POKEMON_CENTER_2F: the Cable Club, 16 maps)

14 x 10 tiles; the ground floor's walls and dotted floor without the Poké Ball
(`pokemon_center_2f_shell`), with two openings in the back wall (columns 5 and 9) that
`glass_doorway.py` fills with closed sliding doors. Along row 3 the desks: `pc_counter.py`'s
straight runs (`counter_run_1/2/3`) and low grey gates (`counter_gate`) at the doors, the
Storage System PC (`pc_terminal`) at column 3 and a link machine (`link_machine.py`) at
columns 8 and 12, each in front of a white pillar (`white_pillar.py`). The escalator down
is the ground floor's; the potted plants and stools along row 9 are the lab's plant and the
ground floor's stools. The GBA's faint Poké Ball and link-cable outlines on the floor are
left out. Not in the demo (no warp to it yet).

### Totals

| Room | Placements | Triangles | Draw surfaces | Texture MP | GLBs |
|---|---|---|---|---|---|
| Brendan's room | 11 | 74k | 84 | 19.4 | 5.8 MB |
| May's room | 11 | 74k | 84 | 19.0 | 5.3 MB |
| May's ground floor | 17 | 73k | 84 | 20.1 | 4.2 MB |
| Brendan's ground floor, sunlit | 17 | 38k | 54 | 2.8 (its light) | 1.8 MB |
| Birch's lab | 39 | 98k | 110 | 10.5 | 3.3 MB |

The texture and GLB columns count each model once, however often the room places it.

`tilecheck.py` was run on the Pokémon Center's two floors, the Mart and both houses: every interaction tile has a piece on it and no blocked tile is empty. What it still lists as floor pieces on walkable tiles is chairs, rugs and mats, the Center counter's wings and the Mart counter's L (both measured by their bounding box, so its empty corner counts).
