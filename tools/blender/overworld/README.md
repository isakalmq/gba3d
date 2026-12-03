# Overworld models

Outdoor models for the 3D layer, built from code in Blender like the interior pieces: the
props that stand all over Hoenn's towns and routes, and Littleroot's lab. They share
`../interior/kit.py` and `../interior/preview.py`, and follow the style, conventions and
colour rules in `../interior/README.md`. The Littleroot house (`../littleroot_house.py`)
is the older model they stand beside: flat colours from the GBA palette and real roof
tiles as geometry.

```
tree.py       the General tileset's round tree               -> godot/assets/overworld/tree.glb
flowers.py    a flower bed tile (metatile 0x004)             -> godot/assets/overworld/flowers.glb
sign.py       the metal signboard (metatile 0x003)           -> godot/assets/overworld/sign.glb
birch_lab.py  Professor Birch's lab, Littleroot's 7x5 block  -> godot/assets/littleroot/birch_lab.glb
```

```bash
blender -b --factory-startup -P tools/blender/overworld/sign.py          # -> godot/assets/overworld/sign.glb
blender -b --factory-startup -P tools/blender/interior/preview.py -- godot/assets/overworld/sign.glb /tmp/sign \
    --outdoor --grid 0,0 --ref crop.png [--no-player] [--views game,hero,front,top,side]
make godot GODOT=godot                                                   # import into the project
```

`--outdoor` renders on grass tiles in the GBA's grass colour (#73c6a5), lit by a sun from
World3D's direction and a sky, so an unshaded horizontal surface comes out at about its
sRGB colour. `--grid X,Y` lines the tiles up with the piece's own: `0,0` for a one-tile
piece, `0,0.5` for the lab, `0.5,-0.15` for a tree.

## How the game places them

Not with a room file: `World3D` dresses the features `MapFeatures` finds in the map grid
(`docs/godot-client.md`, "Nature props" and "Buildings").

| Model | Where | Origin |
|---|---|---|
| `tree` | one per 2x2 tree block, between its two trunk tiles, 0.35 into the trunk row; any turn, size 0.97-1.07 (smaller opens gaps in a forest) | the trunk's base |
| `flowers` | one per flower tile; any turn, size 0.95-1.05 | the tile's centre |
| `sign` | one per sign tile, facing south | the tile's centre |
| `birch_lab` | the lab's 7x5 block; the top row is roof the player walks behind | the middle of the 7x4 building rows |

The props (tree, flowers, sign) are drawn as one MultiMesh per model, made from the first
mesh in the GLB. Each is therefore **one mesh object**, joined with `kit.join` (one surface
per material), with a strict triangle budget, since hundreds of trees are drawn at once.
The lab is placed as a whole scene, like the house: the building is one mesh and its chimney
another, so only the chimney carries the UVs its cement texture needs.

## Budget

| Model | Triangles | Materials | Textures |
|---|---|---|---|
| tree | at most 1,500 | 3 | none |
| flowers | at most 1,200 | 4 | none |
| sign | at most 1,500 | 6 | none |
| building | at most ~15k | ~14 | none (the house has none either), except the lab's chimney: a 256 px cement texture its script generates |

## Littleroot Town around the lab

`../interior/rooms/littleroot_town.json` puts the lab, its sign and flower bed, and the
trees of the GBA screen around the lab door together for review. Trees include the row-21
trees of the border forest. `room.py` renders it from the game camera next to the
screenshot:

```bash
blender -b --factory-startup -P tools/blender/interior/room.py -- tools/blender/interior/rooms/littleroot_town.json \
    /tmp/town --ref screenshot.png --views game,hero
```

The lab block is metatiles 0x20C-0x24B of the Petalburg secondary tileset (columns 3-9, rows
12-16 of `data/layouts/LittlerootTown/map.bin`), with the door at (7, 16), the sign at
(6, 17) and the flower bed at (3-5, 17-18). The sandy patch at (7, 17), in front of the
door, is metatile 0x201, which the game also puts in front of both houses; it is not
modelled yet.
