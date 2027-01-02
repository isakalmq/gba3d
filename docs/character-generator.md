# Character generator: plan and proof of concept

Status: in use for the player, the rival and 70 other sprites, among them everyone in Rustboro
and Petalburg, both evil teams' grunts and the most common trainers elsewhere (tools/blender/characters). This page is the plan for taking
it to every person sprite in Emerald, and later in other games.

## Why a generator

The game shows about 100 different people sprites (`graphics/object_events/pics/people` in
the decomp: townsfolk, trainer classes, gym leaders, Elite Four, Frontier Brains, Team
Aqua/Magma). The default 3D view uses generated models for the player, the rival
(`BRENDAN_NORMAL`, `MAY_NORMAL` and their `RIVAL_` twins) and every person on the maps of
Rustboro and Petalburg, indoors and out, as well as the Black Belts, fishermen, beauties,
swimmers, sailors, Team Aqua's and Magma's grunts and leaders and others that most routes and towns share. The client matches these by graphics name in `godot/assets/characters/looks_bpee.json`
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
short limbs and mitten hands. No face has a mouth, whatever its expression: brows and eyes carry it. The five close-up references
correspond to `FAT_MAN`, `WOMAN_4`, `SCIENTIST_1`, `MOM` and `TWIN`. The girl in the pink
dress is `WOMAN_4`. `LASS` uses the same hairstyle with a different part and palette.

`BRENDAN_NORMAL` and `MAY_NORMAL` follow Emerald's own pictures: the walking and running
sprites (`graphics/object_events/pics/people/brendan` and `may` in the decomp) decide what reads
at game size, and the trainer pictures (`graphics/trainers/front_pics`, `back_pics`) and the
official Emerald artwork settle the details, such as the half Poké Ball on Brendan's band and the
pockets on May's tunic. Emerald's outfits differ from Ruby and Sapphire's and from the remakes'.

Everyone else follows the walking sprite. Those sprites share four palettes, so named people
with a trainer picture of their own (`NORMAN`, `ROXANNE`, `WALLY`, `ARCHIE`) take the colours of that
picture instead: Wally's hair is green, not khaki.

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
eye level. The game view uses the client's 52° downward angle with an orthographic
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
  "hair": {"style": "sweptails", "colour": "#2A3456", "ties": true, "fused": true}, "accent": "#E04A4A",
  "eyes": {"style": "lashes", "colour": "#2a3a7a"},
  "top": {"style": "tshirt", "colour": "#F6F6F6"}, "bottom": {"style": "skirt", "colour": "#3A4A7A"},
  "shoes": "#2E2E3A"
}
```

| Parameter | Options |
|---|---|
| build | child, teen, slim (a teen with narrow shoulders), adult, broad (an adult with a wider body), wide (wider still, but no deeper), woman, plump, stout, elder, potbelly (an elder with a round belly over the belt); `belly`: how much rounder the belly is |
| hair | long, bob, flared (one carved piece: a fringe swept to one side, chin-length sides that kick out, covers the ears), and more carved cuts, the everyday ones in `crops.py`: bowl, cropped (short all round: what shows under a hat), tuft (a boy's short hair), choppy (the same in rough locks), mushroom, fluffy, combed, wavy, thrown (back from the forehead), lank, cloud, bobbed, receding, shaggy, tousled, quiff, slicked; and in `carved.py`: straight, full, flipped, waved, pigtails, loops, lowtail, bows, buntails, sidewave (long waves swept to one side), halfup (long, with a bow at the back), topbun (all of it tied up), sweptails (two tails, and a fringe from a parting), flicked, neat, parted (two waves with a middle parting, one piece down to the nape), sleek (combed back from the forehead), veil (one long lock over an eye), curtain, bunches, sidelocks (only what falls out of a hood), tonsure (bald on top), tufted (the same with one curl left on the crown), mohawk; in `spikes.py`: upright (tufts that stand up), spiked, windswept, crested, mane (big points, up from a bare forehead and out to the sides), frizz (bald on top, with a wild ring of tufts); and in `updos.py`: fountain (a high tail that falls to all sides), ringlets, wisps (combed back, with two loose wisps in the accent colour), cowlick, bouffant (full and round, with ends that curve in under the chin), puffs, cascade (down to the hips), sidetail, ponytail (high at the back, with a bow in the accent colour), mop, twinbuns, topknot (with two feathers in the accent colour), knotlocks (a topknot, and a lock in front of each ear); twintails, bald |
| head | left out: round; `square`: straight cheeks and a broad jaw |
| hair details | colour, part (left/right), dip, ties, clip, `points` (two that stand out over each ear, on any cut; `low`: that hang down with the hair), `fused` (melts the locks into one piece) |
| hat | beanie, cap, band, bow, straw (`seams`: the thread colour of its stitching), felt, uniform (flat, with a brim all round), visor (a cap; `backwards` lets hair out of the gap; `front` is the colour of the front panel and the top, or with `panel` of the panel alone, or of a strip over the visor with `panel`: `low`), headband (knotted behind), swimcap, hood (Team Magma's, with `horns` and `emblem` colours and `cowl`, its loose foot round the neck), scarf (a sailor's, with Team Aqua's mark), nurse (with a cross), knit (`band` and `emblem` colours, `points` at the back), bandana (`band` colour, knotted behind), beret, sailor (small and round, in a turned-up `band`), chef, headdress (a maid's frill), and in `headgear.py`: flowers (`band`: their middles), captain (white top, `band` and `emblem`), newsboy, bucket (`band`), helmet (a cyclist's, `front`: its ridges), crest (a metal band with a tall plate, `emblem`: its stone), winged (a close helmet, with plumes and a tail in the hair's colour); `size` (a beret's), `peak` (how far a visor reaches), `tip` (how many degrees the hat is tipped back), `weave` (a straw hat's second colour) |
| eyes | round, lashes, big, dot (3D), narrow, closed (drawn), iris colour, `flicks` (long lashes at the outer corner), `lid` (heavy upper lids) |
| neckwear | tie, skinny, tucked (into a sweater), cravat, ribbon, kerchief, sailor (a scarf under a sailor's collar), bow (a big bow tie), with `colour` |
| jacket | `colour`, `style` (open, or `suit`: buttoned at the waist), `sleeves` (long/short, or `none` for a vest), `pockets` colour (a vest's), `lapels` colour, `bands` colour (metal rings round the arms), `edge` colour (braid down the front), `hem` height |
| top | tshirt, longsleeve, tank, bandeau (bare shoulders and waist), dress, tunic (short dress over shorts), sleeves (none/short/long), hem colours, collar (true, `stand`, `points`, `sailor` (wide, over the shoulders), with `collar_colour` and `collar_stripes`, or `ruff`: folded lace), `sleeve_colour`, cuffs (with `cuff_colour`), `crop` (ends above the waist), `fitted` (drawn in at the waist), `mark` colour (Team Magma's mark on the chest), `panels` (a jersey's second colour), `zip` colour, `pockets`, `stripe` colour and number of `stripes`, `buttons` colour (in two rows with `breasted`), `crossed` (a robe's collar), `vneck` (the colour of the shirt inside a sweater, with a `rib` colour), `necklace` colour (a chain with a medallion), `yoke` colour (over the shoulders), `hem_colour`, `number` (a runner's, on the chest), `swimsuit` (a swimmer's; leave the top out for a bare chest), `apron` on a dress (`full` or `half`; uses trim colour) |
| bottom | `apron` on trousers (`long`, a cook's, or `bib`; uses trim colour), pants, wide, shorts, briefs (very short: swimming trunks), bikeshorts, flared (narrow at the thigh), cropped (`side` and `leggings` colours), skirt (`apron`: `half`), longskirt, `hem_at` (the height a skirt ends at), `print` colour (big flowers, with a knot at the hip), `socks` colour, `anklets` colour, `warmers` colour (leg warmers, in three `rolls` or more), `cuff_colour` (the ends of the trouser legs), `leggings` under a skirt |
| gloves | `colour`, `fingers` colour (left out: fingerless), `wrist` (a wristband's two colours, in three `rolls` or more) |
| bag | backpack (with a strap across the chest), hippack (on the belt), satchel (behind the left hip, its strap over the right shoulder), with `lid`, `buckle` and `strap` colours |
| arms | `front` (hands folded), `back` (hands behind the back), `hold` (in front of the chest), `swim` (on the water), `microphone`, `camera`, `staff` (in the right hand), `ring` (on a swimming ring), `carry` (a pole over the shoulder); the same in every clip |
| stance | `stands`: how someone holds their arms while they stand still (`hip`, `hips`; only for a build whose belly is wide enough for the hands to rest on); in the other clips the arms swing. `stoop`: how many degrees the back is bent |
| extras | `brawn` (how thick the arms are: 1 is usual), holds (`console`, `microphone`, `camera`, `staff`, `net`, `rod`), `ring` colour (a swimming ring round the waist) and `ring_stripes`, `wings` colour, glasses, `lenses` (a colour for solid lenses, such as dark glasses; `round_lenses` fills a round frame), `goggles` (`colour` and `lenses`), blush, brows (`brows_always`: true or `stern`), beard (true, `jaw`, which leaves the mouth clear, `thin`, a narrow strip along the jaw, `long`, `flowing` (full, and over the whole chest), `circle` or `goatee`), moustache (true, `thin` or `large`), coat, belt (true or a colour), `belt_knot`, `belt_bow` (tied behind), `buckle` colour, pouch, `barefoot`, `sandals`, `earrings` colour, `swims` (see Swimmers), trainers (true, or `sole`, `toe`, `tongue` and `strap` colours), accent and trim colours, rides (see Rig) |

## How the models work

- **Form.** `shapes.py` joins profiles and sweeps into closed control meshes. One
  Catmull-Clark pass rounds the surfaces. `hair.py` layers tapered locks over a fitted
  shell, follows the scalp at the part and adds extra samples along curls.
- **Faces.** `faces.py` fits the eye whites, coloured irises and pupils to a shared
  curved surface. Small highlights sit above it. After mapping the face UVs, the generator
  turns the face 25° up (`GAZE`): the overworld camera looks down at 52°, and a face that
  looks straight ahead folds away from it. Hair hangs straight down all the same, and the
  eyes and brows are drawn level for that view (`FACE_TILT`). Open eyes are a little taller
  than wide (`EYE_ASPECT`), so they look round from there; straight on they are ovals. The 640×128 face atlas has
  neutral, happy, surprised, angry and shut cells, none with a mouth. Use `--expression 0`
  through `--expression 4` in the lineup. Each step shifts the Face material's U offset by
  0.2, and the shut one leaves out the eyes' geometry.
- **Skin.** The game's light leaves skin darker than its recipe colour, so skin, the face
  and the whites of the eyes are exported `SKIN_LIGHT` brighter.
- **Clothing.** `wardrobe.py` builds sleeves and wrists on one continuous arm.
  Stripes follow the same surface as the hem. Lab coats have a folded opening,
  lapels and raised patch pockets.
- **Carved hair.** `carved.py` makes a hairstyle as one surface, like a vinyl figure's hair
  part. List its lobes round the head, each with its own width, length and tip. Keep them
  uneven: equal grooves look like fluted wood. A new cut is usually a row in its `CUTS` table;
  tails, bows and tufts are added on top (`EXTRAS`). `crops.py` has the short, everyday cuts, `spikes.py`
  the ones that stand up in spikes, `updos.py` has the cuts that are tied up, and
  `locks.py` the single locks that they all build with. Under a cap the crown lies flat.
- **Fused hair.** A lock that is only pushed into the hair shows a hard crease there. With
  `fused`, `fuse.py` samples the union of all the pieces on a fine grid, smooths it and thins it
  out, so that spikes and flicks grow out of the hair. Shallow grooves get fainter.
- **Hats.** `headwear.py` makes a cap and its band as one surface between two sloping
  edges. The knit cap's points are drawn out of the cloth itself, and the emblem on its
  band is a print (`BandPrint`). Hats with a brim are tipped back, and the visor is short:
  the game camera looks down from above, and a level brim hides the eyes.
- **Stitching and prints.** `stitching.py` draws seams, rows of stitches and a skirt's flowers in a texture: a flat line on
  the cloth is no reason for geometry. A hat's texture is unrolled, one panel that repeats four
  times, and the rows keep their true width on the cloth up to the top of the crown.
- **Layers.** `tailoring.py` lays jackets, lapels, neckwear and aprons over a finished shirt or
  dress by finding its surface, so they fit any build.
- **Arm poses.** `poses.py` replaces the arms' motion in every clip (`arms`), or in Idle alone
  (`stands`), with one fixed bend, solved from where the hands should be. A `stoop` is added to the
  clips' own motion.
- **Swimmers.** `swimming.py` builds only what shows above the water (`"swims": true`), with
  a ring of foam: the sea is opaque, and the game draws no more either. The model's origin is on
  the water's surface, so a look's `height` is the height above the water.
- **Gear.** `gear.py` lays straps, zips and pocket piping on the finished garment by
  looking for its surface (`shapes.Surface`), so they fit any build and bend with it.
  Smaller pieces of the same colour share a material, as each one is a draw call.
- **Rig.** The Quaternius armature retains Idle, Walk, Run, Jump and SitDown.
  The generator scales leg length and clip translations together, then offsets
  shoulders and stance per build. Sleeves blend across the elbow. Skirts and
  coats blend between the hips and both thighs, using up to three weights. The mittens sit
  partway down the forearm bone; `"rides": true` brings the wrist bone to them, so that the
  client's `BikeRider` puts the hands on a handlebar.
- **Shading.** `contact.py` samples nearby surfaces in Idle and stores short-range
  occlusion in vertex colours. Materials use the same linear exposure as other
  Blender assets. The lineup reverses that exposure for studio lights.
  `CharacterModel` enables vertex colours, wrapped diffuse light and a faint rim
  for generated models. `--generated-characters` previews the remaining generated models.
- **Cost.** The current set ranges from about 20,000 to 58,000 triangles and about
  0.9–2.3 MB per GLB including animation. For a cheaper mesh, use `--subdiv 0`
  with a separate output directory. This keeps the rig and expressions.

## Known limitations

- The camera still favours hair and hats. The walking poses can bend the hems
  sharply, and extreme strides may expose intersections between clothes and limbs.
- Hair follows the head rigidly. Garments use skin weights without cloth simulation.
- The client shows the neutral, surprised and shut faces. Nothing asks for happy or angry yet.

## Plan

1. **Recipes for every person sprite.** Write a recipe for each of the ~100 people
   sprites, from the sprite sheets (the decomp's `graphics/object_events/pics/people`). Colours can be read from
   the sprites' palettes automatically as a starting point (skin, hair, top, bottom by
   the palette slot each region uses), then adjusted by eye. A contact sheet, sprite above
   model, is the review step (`lineup.py` already does the model half).
2. **More parts, as the recipes need them.** Each new part is a function of a few lines:
   hair (Winona's long hair), outfits (triathlete gear, kimono), props held in a hand bone (fishing rod, bug net,
   clipboard). Add them only when a sprite needs them.
3. **Feed the looks data.** A look in `godot/assets/characters/looks_bpee.json` names a
   generated model like any other (`"model": "characters/generated/twin"`).
   Once every sprite with a generated model has a look, the `--generated-characters`
   switch goes away. The recipes stay a build input, keyed by the same graphics names, so
   the looks data says which model a sprite uses and the recipe says what that model looks
   like.
4. **More expressions in the game.** People blink, and look surprised under a "!". Happy (for
   example, while a trainer's victory text is up) and angry are drawn but not used.
5. **A build target and CI check.** `make characters` regenerates every GLB; CI can render
   the lineup and fail when a recipe names an unknown part.
6. **Other games.** The generator itself knows nothing about Emerald: a game supplies its
   own recipes file (`recipes_bpfr.json` for FireRed), and most parts carry over.

Optional later: a small Godot editor scene that edits a recipe with live preview, so
looks can be tuned without a Blender round trip. The generator would stay the source of
truth.
