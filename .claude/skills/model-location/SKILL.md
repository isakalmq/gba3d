---
name: model-location
description: Model a Pokémon map location (a room or interior) in 3D from a GBA screenshot, one Blender model per piece of furniture, each built by its own sub-agent and reviewed by the main loop, with solid colours, optional textures and a review render for each piece. Use when the user gives a screenshot of a location and asks for it to be modelled.
argument-hint: "<screenshot> [map name] [--parallel | --sequence] [extra instructions]"
---

# Model a location from a screenshot

Build every object in a GBA screenshot of a location as its own Blender model, built
headless from code. Then put the room together and render it next to the screenshot, so
the user can review the pieces one at a time.

## How the work is divided

**Split the location into small components, and model each one in its own sub-agent.**
The main loop does not model. It reads the screenshot, plans the room, briefs the
sub-agents, reviews what they return, gives feedback, and assembles the result.

- A room is split into pieces: the shell (floor and walls), then one piece per piece of
  furniture or prop (bed, desk, TV, console, plant, picture, rug, ...).
- A piece that is itself complex is split again. A bookshelf with many items, or a
  machine with separate parts, becomes a shelf unit plus its own small items, each with
  its own agent.
- Every new model is built by a sub-agent with the "Brief for one piece" below. Don't
  build a piece yourself in the main loop, however small it is.
- The main loop's job on each piece is to **verify it and send feedback** (see "Review
  loop"). It never just accepts a result.

Read [AGENTS.md](../../../AGENTS.md) and the [interior kit guide](../../../tools/blender/interior/README.md)
for layout, style, budgets and the worked example. Carry the [architectural style](../../../tools/blender/overworld/README.md#architectural-style)
indoors through consistent scale, rounded edges, coordinated colours and subtle
shading. Use the room's own interaction tiles and proportions. For exteriors,
follow [model-building](../model-building/SKILL.md).

## Inputs

From the arguments and the user's message:

- **Screenshot:** a 240x160 GBA screen, or a larger capture of one. Required. If it is
  only attached to the message, save it to the scratchpad first (see "Images" below).
- **Map name:** the decomp's name, e.g. `LittlerootTown_BrendansHouse_2F`. If it isn't
  given, work it out from the screenshot and `native/data/bpee.json`, and say which one you
  picked.
- **Mode:** `--sequence` (the default) or `--parallel`; see "Sequence or parallel" below.
  It only decides how many sub-agents run at once. Either way every new piece is modelled by
  a sub-agent. If the user didn't say, use sequence and mention that parallel is available.
- **Extra instructions:** anything else the user wrote. These override the defaults below.

## Steps

### 1. Set up

- Check that the tools work:
  - `blender --version`, which should be 4.5 LTS or newer. If it is missing, run
    `tools/setup_cloud.sh`, which installs it to /opt/blender (`docs/cloud.md`).
  - `python3 -c "import PIL, numpy"`.
- Solid materials need no image service. If a texture is unavailable, continue
  with the geometry, palette and review renders. Flag any missing artwork.

### 2. Read the screenshot

- Scale it up 4x with nearest-neighbour and look at it closely.
- Map it to tiles: 16 px per tile, 15x10 tiles on screen. Use the map's size from
  `bpee.json` or the decomp, and work out which tile the player stands on.
- Crop each object at 4x into `$SCRATCH/ref/<piece>.png`, plus a larger crop with its
  surroundings in `<piece>_big.png`. Also crop the floor and wall patterns.
- Identify each object with game knowledge, not just its pixels. In Brendan's room, the
  "bird" picture is a map of Hoenn, the console is a GameCube and the TV is a CRT. If you
  are unsure what something is, ask the user before modelling it.
- Read patterns pixel by pixel instead of guessing:
  - Count the boards per tile and find where the seams fall.
  - Check what really spans the room. In Brendan's room every board runs from wall to
    wall, and the dark dashes are board gaps, not nails.
  - Drawn-in shadows are left to the lighting.
  - So are glare and reflections on glass and screens: white streaks, a pale corner or edge, a
    lighter band. Don't paint them into a texture or model them as strips. Glass and screens are
    `kit.glass` in one plain colour, with only what stands behind it (plates) added; its shader
    draws a reflection that moves with the camera.
- **Find the interaction tiles before placing anything.** Be extra careful here: the game
  acts by tile, so a book, PC, sign or machine modelled one tile off breaks the room.
  Read the map's `bg_events`, `object_events` and `coord_events` in the decomp's
  `data/maps/<Map>/map.json`, its collision in `data/layouts/<Layout>/map.bin` (bits
  10-11) and its tiles' behaviours (TVs and the region map are behaviours, not events);
  `tilecheck.py --fetch` lists them all. Don't place interactive objects from the
  screenshot alone: its 3/4 view draws tops a row above their tiles, and grid overlays can
  be off by one. Follow the README's "Interaction tiles".

### 3. Plan the room

- Write `tools/blender/interior/rooms/<map_snake_case>.json`: size, `wall_y`,
  `player_tile` and one entry per piece, following the README's conventions.
  - Add an `interactions` note listing each event and its tile, and centre the
    interactive part of each piece on its tile (a note on that placement says so).
  - Floor pieces cover the blocked tiles and leave walkable ones clear. Once the room is
    exported, run `tilecheck.py rooms/<room>.json --fetch`: every interaction tile must
    have its piece on it, and fix or explain each other line it prints.
  - On the GBA the top rows of an interior are the back wall seen face-on, so the 3D wall
    stands where the floor starts.
  - Heights: desk top 0.75, walls 2.5 high, pictures hung at about 1.6.
  - Put the back wall where the furniture against it ends on the edge of the first walkable
    row (Brendan's room: Y = -1.1, so the TV ends at -2.0; the ground floors' kitchen: -2.0,
    as row 2 is blocked there). The GBA draws the player over the furniture; a solid 3D
    figure walking along it overlaps furniture that reaches into a walkable row, and floor
    the map blocks looks walkable if nothing covers it.
- **Reuse existing models first, but only if they look like the sprite.** For each object, look through
  `tools/blender/interior/pieces/` and `godot/assets/interior/`, as well as
  `godot/assets/` for the Kenney and Quaternius models and the Littleroot house.
  - If a candidate exists (a TV, a PC, a bed), **compare its likeness before settling on
    it**. Render the candidate (`preview.py`) and put it next to the sprite crop. Check
    shape, proportions, colour, and the telling details. A name match is not enough: a
    potted plant from a model pack can be the wrong species, the wrong pot, or the wrong
    size. If it doesn't match well, don't use it; model a new one, or adapt the old one with
    a variant if it is close.
  - If it matches, place it, and say in the plan that you checked it.
  - If it needs to differ, give the existing script a parameter or a variant (a colour or
    a size) instead of copying it.
  - Model new only when nothing fits.
- Tell the user the plan before modelling:
  - which pieces you'll reuse and which you'll make new;
  - the tile each piece stands on;
  - anything you identified from game knowledge.
- Add the room's table to the README.

### 4. Model each new piece (sub-agents)

Spawn one sub-agent per new piece, with the "Brief for one piece" below. Each piece gets its
own script in `tools/blender/interior/pieces/<piece>.py`, so it can be reviewed and rebuilt
on its own. The main loop does not write these scripts or run the Blender builds itself.

The sub-agent's loop for its piece:

1. Build it with `kit.py` and export it.
2. Start with solid colours. When a pattern matters at gameplay zoom, reuse a
   suitable texture or follow “Keeping texture costs down” below. For new images,
   pass the crop as `--ref` only for artwork such as a picture, use `--tileable` for repeating materials and keep the
   prompt JSON beside the texture.
3. Render it with `preview.py` (`--wall` for pieces against or on a wall), and look at the
   sheet next to the sprite crop.
4. Fix what doesn't match, and repeat. Do at least two rounds.
5. Report back with the sheet.

Then the main loop runs the review loop below. Once a piece passes, show the user the sheet
(SendUserFile) and commit it. Don't wait for the user before going on to the next piece;
their notes come back as revisions.

#### Review loop (main loop)

When a sub-agent returns, **look at the sheet yourself** next to the sprite crop (and the
reference photo, if any). Don't trust the report.

- Check shape and proportions, colours, orientation, scale against the tile and the player,
  the telling details from the brief, the budget, and that textures show what they should
  (not a pattern that doesn't exist in the sprite).
- If it doesn't look right, **send specific feedback and let the sub-agent keep modelling**
  (SendMessage to the same agent, so it keeps its context). Say what is wrong and what to
  compare, for example "the pot is too tall and the leaves are too dark; the sprite has a
  short round pot and bright green leaves".
- If the session can't message an agent that has finished, brief a new one instead: give it
  the full brief, the paths of the piece's script and latest sheet, and the feedback.
- Repeat until it looks right. Only then accept it. If an agent keeps missing after a few
  rounds, brief a fresh one from scratch with the lessons so far.
- Don't fix the piece's script in the main loop to save time. Feedback goes to the agent.

### 5. Put the room together

```bash
blender -b --factory-startup -P tools/blender/interior/room.py -- \
    tools/blender/interior/rooms/<map>.json $SCRATCH/room --ref <screenshot> --samples 32 --views game,hero
```

Check these against the screenshot:
- where each piece stands, and which way it faces;
- scale against the player;
- colour and brightness from the game camera.

Fix the room file yourself; for a piece that is wrong, send feedback to its sub-agent. Then send the user the sheet.

### 6. Put it in the game

1. Set `game_map` in the room file to the bridge's map name, as `bpee.json`'s map table
   gives it (for example `LITTLEROOT_TOWN_BRENDANS_HOUSE_2F`).
2. Run `room.py` with `--views none --game`, then `make godot GODOT=godot`.
3. Check it in the client:
   - `--rom build/emerald.gba --state <a savestate in the room>` (`make rom` builds the
     ROM). `make test` caches savestates in `build/rom-states` (Littleroot, after the
     intro, and later ones); walk into the room from one with `--intents "hold:…"`, or play
     there and press F5.
   - Take a headless screenshot as in `docs/godot-client.md` and compare it with the GBA
     screenshot. If the colours are off, check the materials first. See
     `WorldLighting::set_room` in `client/src/world_lighting.cpp` for indoor lighting.

If Godot is missing, install Godot 4.7.2 (the standard build).

### 7. Revisions

The user reviews each piece. For each note, pass it to the piece's sub-agent (or a fresh one
with the full brief) rather than editing the piece yourself. The agent should:
- change the piece's script, never the GLB;
- re-render;
- send the before/after or a side-by-side with any reference they gave;

Review the result as in the review loop, then commit.

If a note says a piece is wrong overall ("doesn't look like a GameCube"), rebuild it from
scratch against the reference instead of patching it. Compare element by element, and
render from the reference photo's angle.

### 8. Finish

- Report the room's totals: triangles, draw surfaces, texture megapixels and GLB size.
  The `kit.export` lines have them, or sum them over the GLBs.
- Compare the totals with the README's budget.
- Update `README.md` Credits if new third-party assets were used.

## Keeping texture costs down

Image generation is paid per image. Use **Muse Image 2**, `texgen.py`'s default, at about $0.01 each;
Brendan's house cost about $5 with another model, mostly in retries, variants and medium/high quality.
For each room:

- **Reuse textures first.** Look in `tools/blender/interior/textures/` (each has its
  prompt beside it) before generating. Wood grain, plastic, fabric and plaster can be
  shared between pieces and recoloured with `kit.material(..., tint=...)`.
- **If a new generic texture is needed, generate it once**, at 1024x1024 (texgen's default),
  under a generic name (`wood_light.jpg`, not `desk_wood.jpg`), so later rooms reuse them.
  Describe the material and its colours in words, without the sprite as `--ref`: Muse copies its pixels.
- **One image, no `--n` variants** unless the user asks. An OpenAI model at medium or high quality
  (`--model gpt-image-2.6-flare --quality medium`) is only for art the player looks at, such as a
  painting or a poster, that Muse doesn't get right, or for a transparent background.
- **Fix models, not textures.** When a piece looks wrong, change its shape and colours
  before generating new images. Don't regenerate a texture more than once without asking.
- **Use plain colours where a texture wouldn't show**: small parts, metal, glossy plastic.
- **If images were generated, report the spend.** At the end, sum the room's lines in `textures/usage.jsonl` and tell
  the user how many images were generated, and with which model.

## Sequence or parallel

Both modes use sub-agents for modelling, and the main loop reviews every piece.

- **Sequence (default):** run one piece's sub-agent at a time, review it, and send it to the
  user as it's done. It uses less in total, keeps one consistent hand across the room, and
  lets your feedback and the user's notes on one piece shape the next. Order:
  1. the room shell first, because it sets the floor, walls and light;
  2. then the large pieces;
  3. then the small ones.
- **Parallel (`--parallel`, or when the user asks):** start the sub-agents for all new pieces
  at once, in the background, with the brief below. Review each piece as its agent
  finishes, and send it to the user once it passes. The room shell goes first or alongside, and pieces that rest on another (the
  PC on the desk) need the other piece's size, so give them the planned numbers. The
  rules for parallel runs:
  - Each agent touches only its own script, its textures and its GLB.
  - Agents don't run git. You commit as each one reports.
  - `kit.py`, `preview.py` and `room.py` are shared. Agents suggest changes to them in
    their report, and you make them.
  - Renders run on the CPU at the same time, so expect each one to be slower.

Either way, commit and push after each piece, so nothing is lost if the session ends.

## Brief for one piece

Fill this in for each piece and give it to its sub-agent. A fresh agent can't see the
conversation, so include every path and fact it needs:

> Model `<piece>` for `<map>`: `<what it is, using game knowledge>`. It stands on tile
> `<c, r>` (`<against the wall / on the wall / on the desk>`), about `<w x d x h>` tiles. The
> sprite crop is at `$SCRATCH/ref/<piece>.png` (with its surroundings in `_big.png`).
> `<reference photo path, if the user gave one>`.
>
> Write `tools/blender/interior/pieces/<piece>.py` using `kit.py`. Follow the style,
> budget and conventions in `tools/blender/interior/README.md`. The telling details to
> keep from the sprite are `<...>`. Match the room palette and bevels. Start with
> solid colours. Only add restrained textures for details visible in the game view.
> Leave cast shadows and the glare on glass and screens to the renderer: neither painted nor modelled.
>
> Render it with `preview.py --ref <crop> [--wall] --samples 32` into
> `$SCRATCH/previews/<piece>/`, compare it with the sprite crop, and iterate at least twice.
>
> Look critically at your own render before reporting; the main loop will review the sheet
> against the sprite and may send feedback for you to act on.
>
> Report the sheet's path, the triangle count, the GLB size, what you chose and why, and any
> suggestions for the shared tooling.

## Lessons from earlier rooms

- **Look things up.** Check what an object really is before modelling it; the sprite alone
  can mislead.
- **Interactive objects sit on their event tiles.** In Birch's lab the two readable books
  were first put by eye, a third of a tile off (7,1) and (8,1), and the houses' ground-floor
  TVs stood a row below their TV tile, because the sprite's top is drawn a row up. Take
  tiles from the decomp.
- **Real products:** follow a photo of the real thing (the user may give one), but with no
  logos or text. CRT screens are 4:3.
- **Floors and walls:** follow the sprite's pattern exactly: board width, which way the
  boards run, and where the joints are, if any. Don't add detail the sprite doesn't have,
  such as nails.
- **Detail costs memory:** stay within the budget. The game camera shows a small prop at
  about 50 pixels.
- **Light:** `preview.py` and `room.py` are calibrated so renders come out about as bright
  as the GBA's colours. If a render looks washed out or dark, check the material colours
  before changing the lights.
- **Images:** images the user attaches to a message are not files.
  - Save each one to `$SCRATCH/ref/` straight away (it can be recovered from the session
    transcript's base64 if needed).
  - Pass the path to sub-agents; a fresh agent can't see images from the conversation.
  - Don't commit reference images: screenshots and product photos stay out of the repo.

`$SCRATCH` is the session's scratchpad directory. Keep renders and crops there, not in
the repo.
