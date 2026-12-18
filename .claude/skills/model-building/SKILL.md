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

## Build and review

- Adapt the closest script in `tools/blender/overworld/` using the shared Blender
  kit. Match the mapped origin and tile scale. Check the silhouette, door and
  windows against the player before adding trim or shingles.
- Apply the guide's bevels and palette. Start with solid materials and let the
  renderer shade overhangs. Check the [overworld budget](../../../tools/blender/overworld/README.md#budget)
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
