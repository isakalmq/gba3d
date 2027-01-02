# Model viewer

A web page with every person, object and piece of furniture beside what the original game draws,
the most used first, to compare them, turn them round and write down what to fix. Main's is at
<https://isakalmq.se/gba3d/viewer/>, and a PR that changes a model has its own at
`/gba3d/pr-N/viewer/` ([ci.md](ci.md)).

```bash
make viewer SERVE=1     # builds build/viewer and serves it on http://localhost:8100
make viewer-maps        # adds the map tool, build/viewer/maps (needs make client and make godot)
make viewer-check       # draws every model in a headless Chrome, tries the ROM picker, comments and map tool
```

It needs Node, and a ROM (`make rom`, or `ROM=path`). A first build takes about ten seconds once
`gba3d-data` is compiled; later ones only pack the models that changed.

## Using it

- **Sort and search** — "Most used" counts how often the game's maps have each thing. "Without a
  model" shows what is still missing.
- **Location** — only what is in one place: a location as the game names it, with its rooms, or a
  single map. The counts are then that place's. `?at=OLDALE_TOWN` opens it there.
- **The original** — the page draws it from your own ROM, which it finds when the game was played
  in the same browser on the same site, or when it is served on this computer; otherwise it asks
  for it once. The ROM stays in the browser.
- **The model** — drag to turn it, scroll or pinch to zoom. "Game" is the game's own camera. Below it
  are the four directions, each with the sprite the game has for it.
- **Comments** — kept in the browser, for all builds on the site together. "Comments" at the top
  writes them all out as Markdown to paste into a message to an agent: each model with its id, its
  files, where it is in the game, and every comment with the angle it was written from.

## The map tool

`viewer/maps/` has every map: the original beside the client's own 3D render of it, zoomed and moved
together, with the tile under the cursor marked in both. It is the map viewer of the
[README](../README.md#map-viewer), so it has all its layers (walkable, elevation, behaviours, metatile
ids, coordinates, grid, height roles, solved heights, ground classes) and its Metatiles, Tile types,
Classify and 3D modes. Models and maps link to each other.

The ROM's own contents are not in it: `tools/mapviewer/published.py` leaves the original's graphics
and each map's tiles, elevations and behaviours out (walk classes, heights and ground classes, which
are worked out from them, are there), and `web/published.js` reads them from the visitor's
ROM with the viewer's `rom.js`. Without a ROM it shows only the 3D renders.

`make viewer-maps` renders every map from five sides first, about two minutes with three Godots at
once, and afterwards only when the client, the assets or the ROM changed. `MAPS=OLDALE_TOWN,0.1` makes
just those. All of them are about 60 MB, mostly renders: AVIF
(Pillow 11.3+ writes it), with rooms that look the same sharing one picture.

## How it works

`tools/modelviewer/build.py` writes a static site:

- **The catalogue** (`catalogue.py`) — objects are counted by `gba3d-data objects`, which uses the
  bridge's own recognition of them, people from the maps' object events in the ROM (where they
  stand when the map loads, so people a script places don't count), and furniture from the
  rooms in `godot/assets/interior/rooms`. Files no map uses are under "Other".
- **No graphics of the game** — the catalogue has only ids, coordinates and ROM addresses. `web/rom.js`
  decodes sprites and map tiles in the browser.
- **The models** — the full ones from `godot/assets`, not the web build's lighter characters,
  compressed with gltfpack.
- **The look** — the page runs the game's own shaders: `web/godot_shader.js` turns the `.gdshader`
  files into three.js materials and adds the light as Godot's Compatibility renderer does. Which
  material gets which shader, and the sun's and sky's colours, are written again in `web/stage.js`
  after `client/src/world_lighting.cpp`, `world_terrain.cpp` (the berry beds' soil) and
  `character_model.cpp`: change both together. Contact
  shadows, reflections and weather are not there.

A shader that uses a Godot built-in the page doesn't know fails `make viewer-check`; add it to
`FRAGMENT_HEAD` or `VERTEX_HEAD` in `web/godot_shader.js`.
