# Character generator: plan and proof of concept

Status: proof of concept (tools/blender/characters). This page is the plan for taking it
to every person sprite in Emerald, and later in other games.

## Why a generator

The game shows about 100 different people sprites (`graphics/object_events/pics/people` in
the decomp: townsfolk, trainer classes, gym leaders, Elite Four, Frontier Brains, Team
Aqua/Magma). Today 12 of them have a 3D look: one of Quaternius's 10 pack models,
recoloured per material (`client/src/characters.cpp`, moving to
`godot/assets/characters/looks_bpee.json`). Recolouring 10 bodies cannot cover a hiker's
sun hat, a lass's twin tails, Birch's beard or a nurse's cap.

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

A soft vinyl toy, after reference images Isak picked (Dec 2026): a big round head a little
wider than tall, a short round body, stubby limbs with mitten hands, glossy 3D eyes (white,
a dark pupil, a catchlight) and no mouth at rest, chunky hair with a clean fringe, matte
pastel colours. Every part is a coarse cage of primitives; one level of Catmull-Clark
subdivision makes it soft.

## How the proof of concept works

`tools/blender/characters/generate.py` reads `recipes_bpee.json` and writes one GLB per
recipe to `godot/assets/characters/generated/<gfx>.glb`, in about a second each.

A recipe is named after the sprite's object graphics name and says:

```json
"LASS": {
  "build": "teen", "skin": "#F2C2A0",
  "hair": {"style": "twintails", "colour": "#1f2a4a", "ties": true}, "accent": "#e03a3a",
  "eyes": {"style": "lashes", "colour": "#2a3a8a"},
  "top": {"style": "tshirt", "colour": "#f2f2f2"}, "bottom": {"style": "skirt", "colour": "#2a3a6a"},
  "shoes": "#2a2a3a"
}
```

| Parameter | Values in the POC |
|---|---|
| build | child, teen, adult, woman, stout, elder (head size, body width and depth, belly, limb thickness, leg length, cheeks, stoop) |
| hair | short, spiky, swept, long, bob, ponytail, twintails, bun, afro, receding, bald; colour; part (left/right), dip (fringe point), sides, ties, clip |
| hat | beanie, cap, sunhat, band, bow |
| eyes | round, lashes, big, dot (3D); narrow, closed (drawn); pupil colour; glasses, blush, brows, beard |
| top | tshirt, longsleeve, tank, dress; sleeves (none/short/long); hem stripes; a lab coat over it |
| bottom | pants, shorts, skirt, longskirt |
| colours | skin, hair, top, bottom, shoes, hat, accent (belt, ties), clip, coat, pupils, glasses, hem stripes |

- **Rig and animations.** The body is skinned to the rig of Quaternius's Ultimate Animated
  Character Pack, already in the project, and keeps its Idle, Walk, Run, Jump and SitDown
  clips. So a generated character is a drop-in for `CharacterModel`: same bone names
  (feet for ledge jumps, hips for the bike), same clip names, no client changes. Weights
  are computed per part from the distance to the part's bones (two bones at most per
  vertex), so they are deterministic and need no manual painting.
- **Re-proportioned rig.** The pack's rig has long legs and narrow shoulders. Per build,
  the generator shortens the legs (everything below the hips scaled by k towards the
  ground, the upper body lowered to meet them) and moves the arm chains out, then scales
  every location key in the clips by the same k, so the baked leg rotations still land the
  feet where the clips put the foot bones. Walking and running look right in the renders;
  the mesh is built on the pack's proportions and moved the same way.
- **Hair and hats** are caps whose rim follows a hairline function (high over the
  forehead, at the ears, low at the back, with a part or a point), and whose lip rolls in
  under the rim, so the edge is a clean rounded line rather than an intersection.
- **Budget.** 6,000 to 9,000 triangles after subdivision (1,500 to 2,100 for the cage,
  `--subdiv 0`), up to 15 materials, one 512x128 face texture, about 390 KB per GLB (much
  of it the animation clips). The pack's own models are 3,200 triangles; the image-to-3D
  results were tens of thousands. The cage is a ready-made low LOD (for the web build or
  crowds): same recipe, `--subdiv 0`.
- **Materials** are named for what they are (Skin, Hair, Shirt, Pants, Shoes, Hat, Coat,
  Accent, Face), so a look can still recolour a generated model, the way the client
  recolours the pack's models now.
- **Faces and expressions.** Round eyes are geometry. The front of the head carries an
  opaque face texture in the skin colour: one cell each for neutral, happy, surprised and
  angry, with the mouth, brows and blush (and the eyes, for the drawn styles). A client
  switches expression by moving the Face material's UV offset by a quarter per step; the
  game doesn't ask for expressions yet. Blinks and happy eyes for the 3D eyes would be
  blend shapes (not done yet).
- **In the game:** `--generated-characters` makes the 3D view use a generated model for
  every sprite that has one (and for the player), at the height its hand-made look gives.
  It is a switch for the proof of concept only.

```bash
blender -b --factory-startup -P tools/blender/characters/generate.py            # all recipes
blender -b --factory-startup -P tools/blender/characters/generate.py -- --only LASS,HIKER
blender -b --factory-startup -P tools/blender/characters/lineup.py -- /tmp/lineup.png \
    godot/assets/characters/generated/*.glb [--pose Walk --frame 8] [--view game] [--expression 1]
make godot GODOT=godot                                                           # import
godot --path godot -- --rom build/emerald.gba --3d --generated-characters
```

## Known issues in the POC

- Hair is smooth blobs: no strands, waves or locks like the reference images have (those
  would be extra shapes per style, or a normal map).
- The game's camera looks steeply down, so in game the head and hair are most of what
  shows; the hair colour and shape carry a character more than the face does.
- A lab coat or skirt over walking legs can let the legs poke through at the sides.
- Long hair doesn't sway, and nothing is cloth-simulated.
- 3D eyes don't blink or change with expressions yet.

## Plan

1. **Recipes for every person sprite.** Write a recipe for each of the ~100 people
   sprites, from the sprite sheets (`tools/extract_sprites.py`). Colours can be read from
   the sprites' palettes automatically as a starting point (skin, hair, top, bottom by
   the palette slot each region uses), then adjusted by eye. A contact sheet, sprite above
   model, is the review step (`lineup.py` already does the model half).
2. **More parts, as the recipes need them.** Each new part is a function of a few lines:
   more hats (nurse cap, Team Aqua bandana, Team Magma hood, swim caps), hair (Wallace,
   Steven, Winona's long hair), outfits (swimsuits, triathlete gear, kimono, uniforms,
   backpacks for hikers and campers), props held in a hand bone (fishing rod, bug net,
   clipboard). Add them only when a sprite needs them.
3. **Feed the looks data.** When `godot/assets/characters/looks_bpee.json` lands, a look
   names a generated model like any other (`"model": "characters/generated/lass"`), and
   the `--generated-characters` switch goes away. The recipes stay a build input, keyed by
   the same graphics names, so the looks data says which model a sprite uses and the
   recipe says what that model looks like.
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
