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
| Solved heights, styles and ground per tile | `native/data/heights_bpee.json` | `tools/heights/export.py` |
| Window looks (dialogue box, frames) | `godot/assets/ui/windows_bpee.json` | `tools/gen_window_styles.py` |
| Character looks: which 3D model and colours stand in for which sprite, and the player's by gender | `godot/assets/characters/looks_bpee.json` | hand-written ([godot-client.md](godot-client.md)) |

The C++ that reads game memory (`snapshot.cpp`: menus, the PC, Fly's steps) is still
written against Emerald's structures. Its symbols, constants and the structs' field offsets
and sizes (`OBJECT_EVENT_LOCAL_ID`, `TASK_SIZE`, `SPRITE_DATA`... in `constants`) come from
`bpee.json`, and arrays are as long as their symbol's size says; the generator checks each
array is a whole number of its struct (`check_layouts`). Bit positions inside a bitfield, and
which task `data[]` slot means what, stay next to the code that reads them. How it reads
them is code, which a second game will need its own version of. The map buffer's format
(`gen3::MapOffset`, the block masks in `data.hpp`) is the same in every Gen 3 game.

## Which game runs

The ROM's header names its game (the 4-byte game code at 0xAC: `BPEE`). The bridge
compiles in each game's files and finds them by that code (`emerald::find_game`,
`native/src/games.hpp`): a `Game` holds its `Data`, `Tiles`, `ObjectMap` and `Heights`.
The client opens a ROM, reads its code and uses that game's data throughout, and loads
the Godot-side files by the same code (`windows_<code>.json`, `looks_<code>.json`). A ROM
whose code has no data is refused with the codes that do. `Tiles::of(d)` and
`ObjectMap::of(d)` find a game's tables by `d.game_code`.

Adding a game means adding its files to `native/data` (and `godot/assets`), embedding
them in `native/CMakeLists.txt` and listing them in `games.cpp`'s table. The data tests
parse every listed game.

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
  | `tall_grass` | grass with encounters | both views: tall grass |
  | `pond` | still freshwater | 3D pond shading and earthen banks |
  | `ocean` | open sea, deep sea, seaweed and ocean currents | 3D swells and breaking foam |
  | `waterfall` | a waterfall | 3D: shaped by the terrain like rock; heights: `face_s` |
  | `ledge_s`, `_n`, `_e`, `_w` | a ledge jumped across that way | ledges (`ledges.hpp`); heights: the same role |
  | `ledge_se`, `_ne`, `_nw`, `_sw` | a ledge's outside corner (drops both ways, can't be jumped) | ledges; heights: `ledge_s+ledge_e` and so on |

  A behaviour that isn't listed has no class. Classes are matched by the exact name:
  code never guesses from a behaviour's name (`MB_INDOOR_ENCOUNTER` has "DOOR" in it).
- `grass_tufts`: per tileset, the metatiles of plain grass that the views dress with a few
  tufts.

The height solver's behaviour defaults come from these classes (`CLASS_ROLES` in
`tools/heights/heights.py`). `roles_<game>.json`'s own `behaviors` section is still
read first, for a game whose behaviour means something else for heights.
