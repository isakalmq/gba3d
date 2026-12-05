---
name: model-location
description: Model a Pokémon map location (a room or interior) in 3D from a GBA screenshot, one Blender model per piece of furniture, with generated textures and a review render for each piece. Use when the user gives a screenshot of a location and asks for it to be modelled.
argument-hint: "<screenshot> [map name] [--parallel | --sequence] [extra instructions]"
---

# Model a location from a screenshot

Build every object in a GBA screenshot of a location as its own Blender model, built
headless from code. Then put the room together and render it next to the screenshot, so
the user can review the pieces one at a time.

The tooling lives in `tools/blender/interior/`. Read its `README.md` first: it covers the
layout, style, budget and conventions, and has a worked example (Brendan's room). Follow
`AGENTS.md` too.

## Inputs

From the arguments and the user's message:

- **Screenshot:** a 240x160 GBA screen, or a larger capture of one. Required. If it is
  only attached to the message, save it to the scratchpad first (see "Images" below).
- **Map name:** the decomp's name, e.g. `LittlerootTown_BrendansHouse_2F`. If it isn't
  given, work it out from the screenshot and `bridge/data/bpee.json`, and say which one you
  picked.
- **Mode:** `--sequence` (the default) or `--parallel`; see "Sequence or parallel" below.
  If the user didn't say, use sequence and mention that parallel is available.
- **Extra instructions:** anything else the user wrote. These override the defaults below.

## Steps

### 1. Set up

- Check that the tools work:
  - `blender --version`, which should be 4.5 LTS or newer. If it is missing, install the
    LTS build to /opt and link it to /usr/local/bin.
  - `python3 -c "import PIL, numpy"`.
  - One cheap texgen call to check the OpenAI image API (for example `--quality low` at
    1024x1024).
- If the image API fails, tell the user and stop. In a Claude Code cloud session the
  network proxy adds the key; read the environment docs if the call is refused.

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
- **Find the interaction tiles before placing anything.** Be extra careful here: the game
  acts by tile, so a book, PC, sign or machine modelled one tile off breaks the room.
  Read the map's `bg_events`, `object_events` and `coord_events` in the decomp's
  `data/maps/<Map>/map.json`, its collision in `data/layouts/<Layout>/map.bin` (bits
  10-11) and its tiles' behaviours (TVs and the region map are behaviours, not events);
  `tilecheck.py --fetch` lists them all. Don't place interactive objects from the screenshot alone: its 3/4 view draws
  tops a row above their tiles, and grid overlays can be off by one. Follow the README's
  "Interaction tiles".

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
- **Reuse existing models first.** For each object, look through
  `tools/blender/interior/pieces/` and `godot/assets/interior/`, as well as
  `godot/assets/` for the Kenney and Quaternius models and the Littleroot house.
  - If a fitting model exists (a TV, a PC, a bed), place that one.
  - If it needs to differ, give the existing script a parameter or a variant (a colour or
    a size) instead of copying it.
  - Model new only when nothing fits.
- Tell the user the plan before modelling:
  - which pieces you'll reuse and which you'll make new;
  - the tile each piece stands on;
  - anything you identified from game knowledge.
- Add the room's table to the README.

### 4. Model each new piece

Use the "Brief for one piece" below. Each piece gets its own script in
`tools/blender/interior/pieces/<piece>.py`, so it can be reviewed and rebuilt on its own.

For each piece, the loop is:

1. Build it with `kit.py` and export it.
2. Reuse or generate its textures with `texgen.py` (`gpt-image-2.6-flare`; the flare and
   sunburst variants are the only 2.6 models), following "Keeping texture costs down". Pass the sprite crop as `--ref`, use `--tileable`
   for repeating materials, and keep the `.json` beside each texture.
3. Render it with `preview.py` (`--wall` for pieces against or on a wall), and look at the
   sheet next to the sprite crop.
4. Fix what doesn't match, and repeat. Do at least two rounds.
5. Show the user the sheet (SendUserFile) and commit the piece. Don't wait for the user
   before going on to the next piece; their notes come back as revisions.

### 5. Put the room together

```bash
blender -b --factory-startup -P tools/blender/interior/room.py -- \
    tools/blender/interior/rooms/<map>.json $SCRATCH/room --ref <screenshot> --samples 32 --views game,hero
```

Check these against the screenshot:
- where each piece stands, and which way it faces;
- scale against the player;
- colour and brightness from the game camera.

Fix the room file or the pieces, then send the user the sheet.

### 6. Put it in the game

1. Set `game_map` in the room file to the bridge's map name, as `bpee.json`'s map table
   gives it (for example `LITTLEROOT_TOWN_BRENDANS_HOUSE_2F`).
2. Run `room.py` with `--views none --game`, then `make godot GODOT=godot`.
3. Check it in the client:
   - With a ROM: `--rom emerald.gba --state <a savestate in the room> --3d`.
   - Without one, `FakeEmerald`'s demo has Brendan's house. For a new room, add the map
     to the demo (its collision rows and a warp to it) with a bridge test, as AGENTS.md
     asks.
   - Take a headless screenshot as in `docs/godot-client.md` and compare it with the GBA
     screenshot. If the colours are off, check the materials first; `World3D.IndoorLight`
     is shared by all rooms.

If Godot or .NET is missing, install Godot 4.7.2 (.NET) and the .NET 8 SDK.

### 7. Revisions

The user reviews each piece. For each note:
- change the piece's script, never the GLB;
- re-render;
- send the before/after or a side-by-side with any reference they gave;
- commit.

If a note says a piece is wrong overall ("doesn't look like a GameCube"), rebuild it from
scratch against the reference instead of patching it. Compare element by element, and
render from the reference photo's angle.

### 8. Finish

- Report the room's totals: triangles, draw surfaces, texture megapixels and GLB size.
  The `kit.export` lines have them, or sum them over the GLBs.
- Compare the totals with the README's budget.
- Update `README.md` Credits if new third-party assets were used.

## Keeping texture costs down

Image generation is paid per image, by quality and size; Brendan's house cost about $5,
mostly in retries, variants and medium/high quality. For each room:

- **Reuse textures first.** Look in `tools/blender/interior/textures/` (each has its
  prompt beside it) before generating. Wood grain, plastic, fabric and plaster can be
  shared between pieces and recoloured with `kit.material(..., tint=...)`.
- **Generate generic materials once**, at `--quality low` (texgen's default) and 1024x1024,
  under a generic name (`wood_light.jpg`, not `desk_wood.jpg`), so later rooms reuse them.
- **Medium or high quality only for art the player looks at**: a painting, a poster, a
  screen image. One image, no `--n` variants unless the user asks.
- **Fix models, not textures.** When a piece looks wrong, change its shape and colours
  before generating new images. Don't regenerate a texture more than once without asking.
- **Use plain colours where a texture wouldn't show**: small parts, metal, glossy plastic.
- **Report the spend.** At the end, sum the room's lines in `textures/usage.jsonl` and tell
  the user how many images were generated, and at what quality.

## Sequence or parallel

- **Sequence (default):** model the pieces one after another yourself, sending each to the
  user as it's done. It uses less in total, keeps one consistent hand across the room, and
  lets the user's notes on one piece shape the next. Order:
  1. the room shell first, because it sets the floor, walls and light;
  2. then the large pieces;
  3. then the small ones.
- **Parallel (`--parallel`, or when the user asks):** start one sub-agent per new piece,
  in the background, with the brief below, and send each piece to the user as its agent
  finishes. The room shell goes first or alongside, and pieces that rest on another (the
  PC on the desk) need the other piece's size, so give them the planned numbers. The
  rules for parallel runs:
  - Each agent touches only its own script, its textures and its GLB.
  - Agents don't run git. You commit as each one reports.
  - `kit.py`, `preview.py` and `room.py` are shared. Agents suggest changes to them in
    their report, and you make them.
  - Renders run on the CPU at the same time, so expect each one to be slower.

Either way, commit and push after each piece, so nothing is lost if the session ends.

## Brief for one piece

Fill this in for each piece, for yourself or for a sub-agent:

> Model `<piece>` for `<map>`: `<what it is, using game knowledge>`. It stands on tile
> `<c, r>` (`<against the wall / on the wall / on the desk>`), about `<w x d x h>` tiles. The
> sprite crop is at `$SCRATCH/ref/<piece>.png` (with its surroundings in `_big.png`).
> `<reference photo path, if the user gave one>`.
>
> Write `tools/blender/interior/pieces/<piece>.py` using `kit.py`. Follow the style,
> budget and conventions in `tools/blender/interior/README.md`. The telling details to
> keep from the sprite are `<...>`. Generate textures with `texgen.py`.
>
> Render it with `preview.py --ref <crop> [--wall] --samples 32` into
> `$SCRATCH/previews/<piece>/`, compare it with the sprite crop, and iterate at least twice.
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
