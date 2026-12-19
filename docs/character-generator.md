# Character generator: plan and proof of concept

Status: in use for six sprites (tools/blender/characters). This page is the plan for taking
it to every person sprite in Emerald, and later in other games.

## Why a generator

The game shows about 100 different people sprites (`graphics/object_events/pics/people` in
the decomp: townsfolk, trainer classes, gym leaders, Elite Four, Frontier Brains, Team
Aqua/Magma). The default 3D view uses generated models for six resident sprites.
Littleroot uses `TWIN`, `FAT_MAN` and `BOY_2`. Oldale uses `GIRL_3`, `MART_EMPLOYEE`
and `MANIAC`. The client matches these by graphics name in `godot/assets/characters/looks_bpee.json`
wherever they appear. The game controls their positions and visibility. For example,
the Mart employee starts at (13, 14) before the Potion event and returns to (13, 7).
Other looks still use the Quaternius pack or a fallback capsule by default.

Image generation plus image-to-3D was tried: the results were heavy (tens of thousands of
triangles), lumpy, inconsistent from one character to the next, and their baked textures
did not look good. Characters need to be low-poly, in one consistent style, and easy to
change, so they are better built from parameters than from pictures.

## Options considered

| Option | Licence | Fit |
|---|---|---|
| **Our own parametric generator in Blender (chosen)** | ours | Every part is a few primitives sized by parameters, so style, budget and naming are ours to control; runs headless (`blender -b`) in CI and the cloud container, like the existing models in `tools/blender/` |
| Quaternius Universal Base Characters + hairstyles | CC0 | Good rig, 20 hairstyles, but about 13k triangles per character and a realistic-ish style; the free part is only a subset |
| Quaternius Modular Character Outfits | CC0 | Fantasy outfits, no modern clothes or Pokémon-style hair |
| MakeHuman / MPFB 2 | code GPL/AGPL, assets and exports CC0 | Realistic adult proportions and dense meshes; would need heavy decimation and restyling to look like a GBA sprite, and its export exception is tied to unmodified official builds |
| Image to 3D (tried) | varies | Too heavy, inconsistent, poor textures |

## Style

The recipes aim for soft vinyl figures with round cheeks, large inset eyes,
short limbs and mitten hands. Neutral faces have no mouth. The five close-up references
correspond to `FAT_MAN`, `WOMAN_4`, `SCIENTIST_1`, `MOM` and `TWIN`. The girl in the pink
dress is `WOMAN_4`. `LASS` uses the same hairstyle with a different part and palette.

## Regenerate and review

Run these commands from the repository root. Generation uses Blender's bundled Python.
The unit test reads the exported GLBs directly. Run the Godot import after changing them
so it also refreshes the extracted face textures.

```bash
chars=tools/blender/characters
blender -b --factory-startup --python-exit-code 1 -P "$chars/generate.py"
python3 -m unittest tools.blender.characters.test_generated
make godot GODOT=godot
godot --path godot -- --rom build/emerald.gba --generated-characters
```

For a quick iteration, export a subset to a scratch directory. The lineup imports
the GLBs again, including their rig, clips, face texture and vertex shading.

```bash
blender -b --factory-startup --python-exit-code 1 -P "$chars/generate.py" -- \
    --only FAT_MAN,WOMAN_4,SCIENTIST_1,MOM,TWIN --out /tmp/figures
blender -b --factory-startup --python-exit-code 1 -P "$chars/lineup.py" -- \
    /tmp/front.png /tmp/figures/*.glb --studio --res 2460x690 --samples 24
blender -b --factory-startup --python-exit-code 1 -P "$chars/lineup.py" -- \
    /tmp/stride.png /tmp/figures/*.glb --view game --yaw 32 --pose Walk --frame 9 --res 2000x560
```

Denoising runs where OpenImageDenoise is available. Pass `--no-denoise` to skip it.
The front camera sits 12° above
eye level. The game view uses the client's 60° downward angle with an orthographic
camera. Use `--yaw 90` for a profile or `--yaw 180` to check the back. The default
lineup gives all models equal height. Pass `--heights twin=1.1,mom=1.6` to compare
different heights. Review the silhouette, hairline, cuffs and hem at a few walk and
run frames as well as in Idle.

## Recipes

`generate.py` reads `recipes_bpee.json` and writes one GLB per object graphics name
to `godot/assets/characters/generated/<gfx>.glb`. This example shows the main fields.

```json
"LASS": {
  "build": "teen", "skin": "#F7C59D",
  "hair": {"style": "twintails", "colour": "#2A3456", "ties": true}, "accent": "#E04A4A",
  "eyes": {"style": "lashes", "colour": "#2a3a7a"},
  "top": {"style": "tshirt", "colour": "#F6F6F6"}, "bottom": {"style": "skirt", "colour": "#3A4A7A"},
  "shoes": "#2E2E3A"
}
```

| Parameter | Options |
|---|---|
| build | child, teen, adult, woman, stout, elder |
| hair | short, spiky, swept, long, bob, ponytail, twintails, bun, afro, receding, bald |
| hair details | colour, part (left/right), dip, sides, ties, clip |
| hat | beanie, cap, sunhat, band, bow |
| eyes | round, lashes, big, dot (3D), narrow, closed (drawn), iris colour |
| top | tshirt, longsleeve, tank, dress, sleeves (none/short/long), hem colours, collar, cuffs, apron (uses trim colour) |
| bottom | pants, shorts, skirt, longskirt |
| extras | glasses, blush, brows, beard, coat, belt, pouch, trainers, accent and trim colours |

## How the models work

- **Form.** `shapes.py` joins profiles and sweeps into closed control meshes. One
  Catmull-Clark pass rounds the surfaces. `hair.py` layers tapered locks over a fitted
  shell, follows the scalp at the part and adds extra samples along curls.
- **Faces.** `faces.py` fits the eye whites, coloured irises and pupils to a shared
  curved surface. Small highlights sit above it. The generator inclines the head
  11° toward the overworld camera after mapping the face UVs. The 512×128 face atlas
  has neutral, happy, surprised and angry cells. Use `--expression 0` through
  `--expression 3` in the lineup. Each step shifts the Face material's U offset by 0.25.
- **Clothing.** `wardrobe.py` builds sleeves and wrists on one continuous arm.
  Stripes follow the same surface as the hem. Lab coats have a folded opening,
  lapels and raised patch pockets.
- **Rig.** The Quaternius armature retains Idle, Walk, Run, Jump and SitDown.
  The generator scales leg length and clip translations together, then offsets
  shoulders and stance per build. Sleeves blend across the elbow. Skirts and
  coats blend between the hips and both thighs, using up to three weights.
- **Shading.** `contact.py` samples nearby surfaces in Idle and stores short-range
  occlusion in vertex colours. Materials use the same linear exposure as other
  Blender assets. The lineup reverses that exposure for studio lights.
  `CharacterModel` enables vertex colours, wrapped diffuse light and a faint rim
  for generated models. `--generated-characters` previews the remaining generated models.
- **Cost.** The current set ranges from 23,928 to 44,680 triangles and about
  1.0–1.8 MB per GLB including animation. For a cheaper mesh, use `--subdiv 0`
  with a separate output directory. This keeps the rig and expressions.

## Known limitations

- The camera still favours hair and hats. The walking poses can bend the hems
  sharply, and extreme strides may expose intersections between clothes and limbs.
- Hair follows the head rigidly. Garments use skin weights without cloth simulation.
- The client uses the neutral expression. Geometric eyes do not blink yet.

## Plan

1. **Recipes for every person sprite.** Write a recipe for each of the ~100 people
   sprites, from the sprite sheets (the decomp's `graphics/object_events/pics/people`). Colours can be read from
   the sprites' palettes automatically as a starting point (skin, hair, top, bottom by
   the palette slot each region uses), then adjusted by eye. A contact sheet, sprite above
   model, is the review step (`lineup.py` already does the model half).
2. **More parts, as the recipes need them.** Each new part is a function of a few lines:
   more hats (nurse cap, Team Aqua bandana, Team Magma hood, swim caps), hair (Wallace,
   Steven, Winona's long hair), outfits (swimsuits, triathlete gear, kimono, uniforms,
   backpacks for hikers and campers), props held in a hand bone (fishing rod, bug net,
   clipboard). Add them only when a sprite needs them.
3. **Feed the looks data.** A look in `godot/assets/characters/looks_bpee.json` names a
   generated model like any other (`"model": "characters/generated/twin"`); six do so far.
   Once every sprite with a generated model has a look, the `--generated-characters`
   switch goes away. The recipes stay a build input, keyed by the same graphics names, so
   the looks data says which model a sprite uses and the recipe says what that model looks
   like.
4. **Expressions in the game.** Give the snapshot or Presentation a way to ask for an
   expression (for example, happy while a trainer's victory text is up, surprised on the
   "!" emote), and set the Face material's UV offset in `CharacterModel`.
5. **A build target and CI check.** `make characters` regenerates every GLB; CI can render
   the lineup and fail when a recipe names an unknown part.
6. **Other games.** The generator itself knows nothing about Emerald: a game supplies its
   own recipes file (`recipes_bpfr.json` for FireRed), and most parts carry over.

Optional later: a small Godot editor scene that edits a recipe with live preview, so
looks can be tuned without a Blender round trip. The generator would stay the source of
truth.
