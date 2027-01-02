# Game data

Everything gba3d knows about a particular game lives in data files, one set per game,
named by the game's code (`bpee` is Pokémon Emerald, US). The code reads those files and
knows only what the files' entries *mean*, which is the same for every Pokémon game. A
second game (FireRed, Ruby) brings its own set of files; ideally no code changes.

## Where each kind of game information lives

| What | File | Made by |
|---|---|---|
| Addresses, symbols, constants, struct layouts (field offsets), enums (behaviours, object graphics, movement actions), maps, text encoding and keypad icons, menu labels | `native/data/bpee.json` | `tools/gen_emerald_data.py`, from the decomp |
| What tiles mean: behaviour classes, grass tufts, the tileset split | `native/data/tiles_bpee.json` | hand-written ([below](#tile-table)) |
| Objects drawn by metatiles (trees, signs, buildings) | `native/data/objects_bpee.json` (and the game-independent catalogue `object_types.json`) | hand-written ([objects.md](objects.md)) |
| Height roles, terrain styles, ground classes | `tools/heights/roles_bpee.json`, `styles_bpee.json`, `grounds_bpee.json` | hand-written ([height-solver.md](height-solver.md)) |
| Solved heights, styles, ground and ground outlines per tile | `native/data/heights_bpee.json` | `tools/heights/export.py` |
| Window looks (dialogue box, frames) | `godot/assets/ui/windows_bpee.json` | `tools/gen_window_styles.py` |
| How each ground class is drawn in 3D (meadow, sand, stone, colour, the line it ends in), for any game | `native/data/ground_looks.json` | hand-written |
| What flies from each burst of ash, water, dust or leaves, for any game | `godot/assets/particles/looks.json` | hand-written ([godot-client.md](godot-client.md)) |
| How the weather turns the 3D light and how its rain falls, for any game | `godot/assets/weather/looks.json` | hand-written ([godot-client.md](godot-client.md)) |
| Character looks: which 3D model and colours stand in for which sprite (people, and things such as an item ball), the player's by gender, and the model of each stage of a berry tree | `godot/assets/characters/looks_bpee.json` | hand-written ([godot-client.md](godot-client.md)) |

The compiled-in files of a game come together as an `emerald::Game` (`native/src/game.hpp`):
its `Data`, `Tiles`, `ObjectMap`, `Heights` and ground looks. The client picks it by the ROM's
game code when it opens the ROM (`Game::find`, so a ROM gba3d has no files for is refused
with its code), and code that has a grid asks the grid's game (`Game::of(*grid.data)`), never
a particular one. A second game adds its files to the table in `game.cpp`.

The C++ that reads game memory (`EmeraldReader`, `emerald_reader.cpp`: menus, the PC, Fly's
steps) is written against Emerald's structures; another game brings a reader of its own that
fills the same `Snapshot` (`snapshot.hpp`). Its symbols, constants and the structs' field offsets
and sizes (`OBJECT_EVENT_LOCAL_ID`, `TASK_SIZE`, `SPRITE_DATA`... in `constants`) come from
`bpee.json`, and arrays are as long as their symbol's size says; the generator checks each
array is a whole number of its struct (`check_layouts`). Bit positions inside a bitfield, and
which task `data[]` slot means what, stay next to the code that reads them. How it reads
them is code, which a second game will need its own version of. The map buffer's format
(`gen3::MapOffset`, the block masks and the ledge jump's curve in `data.hpp`) is the same in
every Gen 3 game; the map data's structs (`MAP_LAYOUT_*`, `MAP_CONNECTION*`,
`TILESET_METATILE_ATTRIBUTES`...) are constants in `bpee.json`, since FireRed's tilesets
differ.

## Tile table

`native/data/tiles_<game>.json` says what a game's tiles mean to the views and to the
height solver. It is read by `emerald::Tiles` (`native/src/tiles.hpp`) and by the height
tools (`tools/mapviewer/rom.py`'s `GameData.tile_classes`).

- `metatiles`: `primary` is how many metatiles a primary tileset has: map metatile ids
  from there on are the secondary tileset's (512 in Emerald, 640 in FireRed). `total` is
  how many a map can use.
- `behaviors`: a metatile behaviour, by the name `bpee.json` gives it, and its class:

  | Class | Means | Used by |
  |---|---|---|
  | `door` | a building's door | 3D: a door model; 2D: drawn as a door |
  | `warp` | stairs, ladders, arrow warps, holes | 2D: drawn as a door |
  | `tall_grass`, `long_grass`, `ash_grass` | grass with encounters | 2D: tall grass; 3D: a tuft per tile, tall blades, a tuft under ash |
  | `pond` | still freshwater | 3D pond shading and earthen banks |
  | `ocean` | open sea, deep sea, seaweed and ocean currents | 3D swells and breaking foam |
  | `shallow` | water the player wades through on foot | 3D: drawn as water, one surface with the sea, lighter and with a beach on its land side |
  | `waterfall` | a waterfall | 3D: shaped by the terrain like rock; heights: `face_s` |
  | `ledge_s`, `_n`, `_e`, `_w` | a ledge jumped across that way | ledges (`ledges.hpp`); heights: the same role |
  | `ledge_se`, `_ne`, `_nw`, `_sw` | a ledge's outside corner (drops both ways, can't be jumped) | ledges; heights: `ledge_s+ledge_e` and so on |

  A behaviour that isn't listed has no class. Classes are matched by the exact name:
  code never guesses from a behaviour's name (`MB_INDOOR_ENCOUNTER` has "DOOR" in it).
- `grass_tufts`: per tileset, the metatiles of plain grass that the views dress with a few
  tufts.
- `water_ledges`: per tileset, the metatiles of water drawn with a low rock ledge along the
  walls beside it. Beside level land the same tiles are the cut bank that land ends in. It is one
  line in the artwork, so `cut_bank` (`bank.gdshaderinc`) draws both.
- `bank_lips`: per tileset, the metatiles of level land drawn with a cut bank's lip along their
  north edge. The water north of one has the open water's metatile, so the land has to say it.
- `ledge_corners`: per tileset, the metatiles that draw a ledge turning back around the low
  ground, and which corner of it (`nw`, `ne`, `sw`, `se`). Where two ledges meet, `ledges.cpp`
  sees the corner itself; this is for ledges that run on into a cliff.

The height solver's behaviour defaults come from these classes (`CLASS_ROLES` in
`tools/heights/heights.py`). `roles_<game>.json`'s own `behaviors` section is still
read first, for a game whose behaviour means something else for heights.
