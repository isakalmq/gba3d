---
name: model-building
description: Build or revise an outdoor building in headless Blender, map it to its original metatiles and review it in Godot. Use for houses, shops, labs and other building exteriors.
argument-hint: "<building or map> [reference image or existing script]"
---

# Model an outdoor building

Read [AGENTS.md](../../../AGENTS.md) and the [architectural style guide](../../../tools/blender/overworld/README.md#architectural-style).
For rooms and furniture use [model-location](../model-location/SKILL.md).

## Identify the footprint

1. Compare the reference with the map layout, tilesets and door warp. Locate the
   entrance, blocked rows and any roof row the player can walk behind.
2. Follow the [object mapping guide](../../../docs/objects.md). Trace the pattern in
   `native/data/objects_bpee.json` to the type, scene and origin in
   `native/data/object_types.json`. Check where else that type appears before
   changing a shared model. Reuse one scene for identical buildings.
3. Preserve existing mappings when only the mesh changes. For a new type, add the
   pattern and model in data. Keep ground details such as sand at a doorstep on
   their own metatiles. Avoid map-specific placement code.

## Get a reference picture

Before modelling a new building, or rebuilding one from scratch, have an image model draw it from all
sides. It costs about $0.02. Skip this when only a detail changes.

1. **Cut out the drawing and read it.** [building_reference.py](../../../tools/blender/building_reference.py)
   enlarges the building's tiles from the map. Write down four things: what is **roof**, what is **wall**,
   where the **doors** are, and what is **hidden** (by rocks, by the view, at the back). The light and paint
   rules under "Build and review" apply here too.
   - The game looks down from the front, so whatever is drawn above the front wall is roof, seen from
     above. Emblems, panels and crystals there lie on the roof: they are not a sign on the front.
   - **Roofs are generally symmetric, and either flat or gabled.** A thin strip above the ridge is the back
     half of a gable. Choose another shape only when the drawing clearly shows one.
2. **Make the turnaround** with Muse Image 2, the script's default. Say in a sentence or two what the building
   is, and leave the details to the drawing: a long list of parts makes the result plainer and less like it.
   Only spell out what isn't clear from the drawing, such as "its roof is flat and level, and the panels and the
   crystal lie on it", or walls that go on behind rocks. Runs of the same
   words differ: make two, with different file names, and pick the one closest to the drawing.

```bash
python3 tools/blender/building_reference.py VERDANTURF_TOWN 7.75,10.75,13.25,15.25 $SCRATCH/house.png   # the drawing
python3 tools/blender/building_reference.py VERDANTURF_TOWN 7.75,10.75,13.25,15.25 $SCRATCH/house.png \
    --about "It is a small log house with a green tiled gabled roof, ..."   # adds house_reference.png
```

3. **Check it against the drawing before modelling.** Look for doors, windows and ornaments that were added
   or lost, the wrong roof, and views that disagree. If something is wrong, add a short note on it to
   `--about` and run it again, at most twice.
4. **Show the user the picture and wait for their go-ahead before modelling.** Send it beside the drawing, with
   the one you would pick if there are several, and say what is wrong or made up in it. Don't start on the model
   until they have approved a picture. If they want changes, make a new one and ask again.

The drawing decides, the picture only helps with the shape. Take sizes, colours and the number of parts from
the tiles: the picture tends to change the height, and it invents the sides and the back. Keep both
images out of the repository. If OpenRouter can't be reached, say so and ask whether to
model from the drawing alone.

## Build and review

- Adapt the closest script in `tools/blender/overworld/` using the shared Blender
  kit. Say what a colour is made of with `kit.glass`, `kit.wood`, `kit.metal` and
  `kit.painted_metal` ([shared finishes](../../../tools/blender/overworld/README.md#shared-finishes)).
  Match the mapped origin and tile scale. Check the silhouette, door and
  windows against the player before adding trim or shingles.
- **Set every window and door back into the wall**, about 0.1 tile, frame included: never flush, and
  never stuck on the front. Cut the opening with `kit.carve(wall, hole)` (any outline) or `kit.cut`
  (a box) and put the glass or the door at the back of it. Only a sill may stand out.
- **Look at how the shadows fall in the sprite.** The game's sun generally stands in the north west, so
  what faces up, north or west is drawn pale, what faces south or east is drawn darker, and a part that
  stands out throws its shadow to its right and below it. (That is the drawing's light. The 3D view's
  own sun stands elsewhere and shades the model by itself.) Zoom in on the sprite's pixels, and for each
  part note where its pale and dark edges and its shadow are, before deciding its shape.
- **Tell paint from parts that stick out**, mostly by those shadows. A part with a dark edge or a shadow
  on its right or lower side stands out from the wall or roof: model it. A dark edge along its top and
  left side, inside its outline, means it is sunk in. A patch of another colour with no shadow is painted
  on: put it flat on the surface, about 0.01 tile off it. When the pixels don't settle it, treat it as
  paint and say so when you show the model.
- Read the sprite's colours before modelling a part. A change of colour across one object is usually
  light on its shape: give the part one colour and model the facet instead. A part drawn with a pale
  and a dark side is round, one drawn in a single tone is flat.
- **Leave out the light drawn on glass.** White streaks across a pane, a pale band at its foot or top and
  panes of two blues are reflections: in 3D they look like stripes stuck on the window. Don't paint
  them or model them. A pane is one flat piece of one `kit.glass` colour, the middle tone of the
  sprite's, and its shader adds a reflection that moves with the camera. Model only what is really there: the
  frame, the bars, a curtain or a blind. If the pixels could be either, it is a reflection.
- Leave out drawn shadows in the same way: the engine casts them.
- Apply the guide's bevels and palette. Start with solid materials and let the
  renderer shade overhangs. When a surface does need a texture, reuse one or generate it with Muse Image 2
  ([texgen.py](../../../tools/blender/interior/texgen.py)'s default), and follow
  [Keeping texture costs down](../model-location/SKILL.md#keeping-texture-costs-down). Check the [overworld budget](../../../tools/blender/overworld/README.md#budget)
  and record triangles, surfaces and texture sizes for the exported GLB.
- Run the commands from the repository root. This example previews the Petalburg
  house. Substitute the target script, variant, model and grid offset as needed.

```bash
blender -b --factory-startup --python-exit-code 1 -P tools/blender/overworld/petalburg_house.py
blender -b --factory-startup --python-exit-code 1 -P tools/blender/interior/preview.py -- \
    godot/assets/overworld/petalburg_house.glb /tmp/petalburg-review \
    --outdoor --grid 0.5,0 --views game,front,side
```

Check the roof edge from the side and compare the gameplay view with nearby
buildings. If mapping data changed, rebuild with `make client` and run
`make test TEST_ARGS='-tc="*object*"'` with the ROM available. Import with `make godot GODOT=godot`. In Godot, walk up to the
door, enter and exit, and check the area behind the roof where accessible.
Review repeated placements for offsets or duplicate buildings. Commit the
re-exported GLB with its script: CI's `models` job fails when they disagree. Share the
gameplay comparison and flag any checks that could not be run.

## Doors that open and close

A door opens by itself in the game view once the model has a door the view can move. No
client or bridge code is needed for a new building. The rules are in
[Doors](../../../tools/blender/overworld/README.md#doors); the steps are:

1. **See if the game animates it.** Look for the door's metatile in `sDoorAnimGraphicsTable`
   (`src/field_door.c` in the decomp). If it is there, its frames in `graphics/door_anims`
   show how it moves: which side the hinge is on, or which way it slides. If it isn't (Devon,
   the Route 104 flower shop), the game never opens it, so leave the door in the building's mesh.
2. **Cut a doorway.** `kit.cut(solid, lo, hi, inside)` takes a box out of each closed solid
   that the doorway passes through (plinth, wall, panels), about a tile deep. `inside` is a
   material in `kit.DOOR_INSIDE`. Add a thin floor in the plinth's colour, and make the frame
   from two jambs and a lintel, not from one panel behind the door.
3. **Make the leaf.** Put every part that moves (panel, glass, knob) in a list of its own and
   call `leaf = kit.door_leaf(parts, "swing_right", hinge)`. The motion is `swing_`, `slide_`
   or `narrow_` with `right` or `left`, as seen from the front. `hinge` is the foot of the edge
   it turns about. Two sliding panes are two leaves.
4. **Set it back.** The leaf stands about 0.1 tile behind the wall's face, never flush or in front.
5. **Export both**: `kit.export([building, leaf], NAME, OUT, BLEND)`. Joining the leaf into the
   building stops it from opening.
   Set `meshes/generate_lods=false` in its `.glb.import`, or ground shadows can vanish from far away.
6. **Check it in Godot.** After `make godot GODOT=godot`, start from a savestate below the door
   and walk in and out. The door is half open about 20 frames after the player starts up:

```bash
xvfb-run -a godot --rendering-driver opengl3 --path godot -- --rom $PWD/build/emerald.gba \
    --state /tmp/below_door.ss1 --zoom 0.6 --intents "wait:10;hold:up,30" --frames 30 --screenshot /tmp/door.png
```

If it stays shut, the leaf's name is wrong or its middle isn't over the map's door tile (the
warp's x and y in the map's `map.json`). If the player shows through a wall or stands in front of
a dark sheet, the doorway isn't deep enough.
