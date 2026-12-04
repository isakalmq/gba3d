# Town models

Outdoor buildings and props for the 3D layer, built from code in Blender like the Littleroot
house (`../littleroot_house.py`), using the shared helpers of the interior tooling
(`../interior/kit.py`, `../interior/preview.py`). The game only loads the GLBs the scripts
write to `godot/assets/town/`.

They are modelled after the GBA's tiles, read from the pokeemerald decomp: `tools/render_map.py`
renders a map the way the GBA draws it and crops buildings for reference (the crops are not
committed, they are Nintendo's art). Colours below were sampled from those tiles.

```bash
python3 tools/render_map.py /opt/pokeemerald PetalburgCity $SCRATCH/petalburg --crop center=18,13,23,17@8
blender -b --factory-startup -P tools/blender/town/pokemon_center.py          # -> godot/assets/town/pokemon_center.glb
blender -b --factory-startup -P tools/blender/interior/preview.py -- godot/assets/town/pokemon_center.glb $OUT \
    --ref $SCRATCH/ref/center.png --ground '#6eae56' --samples 24 --views game,hero,front,top   # -> $OUT/sheet.png
```

## Conventions

- 1 Blender unit = 1 map tile = 1 Godot unit (about a metre). The player is 1.5 tall, so a
  door is at least 1.8 high.
- Blender is Z-up; the front of a building (its door) faces -Y, which the glTF export turns
  into +Z, south in World3D.
- **Origin:** the middle of the footprint at ground level (Z = 0), unless a piece says
  otherwise. The footprint is the tiles the player can't enter, not the whole 2.5D sprite:
  the GBA draws a roof tile row above the footprint that the player walks behind.
  Each piece's brief gives the footprint in tiles and where the door is.
- A script starts with

  ```python
  import os, sys
  sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "interior"))
  import kit
  kit.reset()
  OUT, BLEND = kit.cli(default=os.path.join(kit.ROOT, "godot", "assets", "town"))
  ```

  builds its objects with `kit` and ends with `kit.export([...], "<name>", out=OUT)`.
  The default output folder is `godot/assets/town/`.
- **Style:** the same as the Littleroot house: a clean, low-poly, slightly toy-like
  model of the sprite, with the sprite's colours and telling details (shapes, the pattern
  of the roof, the emblem, the windows) rather than realism. Closed solids, single-sided
  materials, flat colours (`kit.material(name, "#rrggbb", rough=...)`), and a few small
  procedural textures where a pattern is the point (roof tiles, lettering, an emblem).
- **Textures are drawn by code** (numpy / PIL inside the piece's script, written to a temp
  folder, passed to `kit.material(tex=<absolute path>)`; the GLB embeds them), at most
  512 px. Do not call the OpenAI image API for these, and do not paste pixels of the
  reference crops into textures: read the pattern and draw it.
- Colours are written in sRGB as the GBA shows them; `kit.material` scales them by
  `GAME_EXPOSURE` because World3D lights surfaces much brighter than their base colour.
- **Budget:** a building at most ~8k triangles and 6 materials; a small prop ~1k. The game
  camera shows 15 x 10 tiles, about 110 px per tile at 1080p: detail smaller than a
  couple of centimetres never shows.
- Change the script, not the GLB.

## Palette (sampled from the decomp's tiles)

| | |
|---|---|
| grass | `#73c5a4` (the 3D world draws its own greener grass; preview with `--ground '#6eae56'`) |
| sand path | `#decd83`, `#d5b46a`, `#cd9c52` |
| light slate walls | `#bdcde6`, `#9cb4de`, `#dee6ee`, white `#ffffff` |
| dark slate trim | `#414a6a`, `#62627b`, `#83838b` |
| glass | `#62aeee`, `#73bdf6` |
| red | `#cd4152`, `#de6a62` |
| orange | `#ffbd83`, `#ee9473` |
| blue (Mart roof) | `#4a73ac`, `#62a4de`, `#73bdf6` |
| wood | `#d5b46a`, `#cd9c52` |
| hedge | top `#83c562`, side `#398b31`, shadow `#395200` |

## Pieces

| Piece | Script | Footprint (tiles) | Origin |
|---|---|---|---|
| Pokémon Center | `pokemon_center.py` | 4 wide x 3 deep, door in column 1 | middle of the footprint |
| Poké Mart | `poke_mart.py` | 4 x 3, door in column 1 | middle of the footprint |
| Petalburg Gym | `petalburg_gym.py` | main hall 6 x 4 plus a 3 x 1 entrance | middle of the main hall |
| generic house, 4 wide | `petalburg_house.py` (`house_4.glb`) | 4 x 3, door in column 1 | middle of the footprint |
| generic house, 5 wide | `petalburg_house.py` (`house_5.glb`) | 5 x 3, door in column 2 | middle of the footprint |
| hedge | `hedge.py` (`hedge_post.glb`, `hedge_arm.glb`) | one tile | middle of the tile |
| vegetable bed | `vegetable_bed.py` | one tile | middle of the tile |
| Gym sign | `gym_sign.py` | one tile | middle of the tile |

## Drawing textures

Every texture is drawn by the piece's own script, never copied from the game. Blender's
bundled Python has no Pillow, so a script that needs it (the Gym's roof, sign and
windows) re-runs itself under the system `python3 -I` to draw its PNGs into a temp
folder, then builds the model from them. Scripts that only need numpy (the hedges) draw
inside Blender. `ImageFont` falls back to Pillow's default font, so no font file is
needed.
