# Objects

What stands on a map (a tree, a sign, a flower bed, a house, a Pokémon Center, a fence) is
an *object* of a named *type*, and each type has the model that dresses it in 3D. Like
the ground classes, this is data, not code. Sprites (people, items, boulders you push)
are a separate system: these are the objects drawn into the map's metatiles.

## The two tables

**`native/data/object_types.json`** is the catalogue. It is the same for every game, and it
holds each type's label and model:

```json
"tree": {"canopy": true, "label": "Tree", "ground": "free", "fragments": "hide",
         "model": {"props": ["nature/tree", "nature/tree_b"], "at": [1.0, 1.35], "ground": [0, 1],
                   "scale": 0.97, "scale_jitter": 0.1, "nudge": 0.1, "turn": "random"}},
"pokemon_center": {"label": "Pokémon Center",
                   "model": {"scene": "overworld/pokemon_center", "at": [2.0, 2.5]}}
```

A `model` is one kind of thing, named by its key, and each kind has only the fields that mean
something for it (the structs of `emerald::ObjectModel`, a `std::variant` in `native/src/objects.hpp`;
a field the kind doesn't have is an error):

| Key | What it draws |
|---|---|
| `props` | One of these meshes, picked per object |
| `scene` | A whole `.glb` under `godot/assets` |
| `heap` | A mesh that what hides in it scatters |
| `kit` | Six pieces, picked by the neighbours each joins |
| `planks` | One mesh per tile, laid across the run: bridges, docks, rafts |
| `logs` | Logs that float and give under people |

`"model": "nothing"` draws neither a model nor a crate. It is for a type that only says what its ground is:
`water`, for water the game walls off as plain blocked ground (the river's edge on Route 119, the water
round Kyogre in Sootopolis), or one the terrain draws itself.

- **`canopy`** marks a tree footprint where the grass reaches maximum length.
- **`at`** is where the model's origin stands, in tiles from the footprint's top-left.
- **`ground`** is the tile whose height it stands on. The default is the bottom row under
  `at`, where a building's door is.
- **`scale`**, `scale_jitter`, `height_jitter`, `nudge` and `turn` (`none` or `random`) vary the look per object.
  After uniform scaling, `height_jitter` varies the vertical scale by up to half
  its value in either direction. A grey sea rock keeps its origin at the waterline
  while its height varies independently of its footprint. Connected kits must keep
  both jitter values at zero.
- **`heap`** is one someone can hide in (Route 113's ash): it goes as they jump out of it, and is there
  again when they are buried again, on the next visit.
- **`wet`** marks water people walk through (a puddle): their rings spread on it. Where the game calls
  other ground a puddle, as Route 120's marsh, there are none.
- **`flat`** is for what lies on the ground (a puddle, a bed of soil) or is open underneath (an
  arch): the ground round it isn't shaded as at the foot of something that stands there.
- **`cable`** is where a cable is fastened to the model (a pylon's head, the wall of a cable car's
  station): `at`, from the model's origin (`[x, up, z]`), and the `mesh` of the cable, which lies along x
  from 0 to 1. The view draws it out from one fastening to the next, wherever the ground puts them. Which
  objects it joins is in the game's drawing: see `cables` below.
- **`sways_from`** is for a plant that the game sways in the wind (`sways` below): the height
  in tiles up to which it stands still. Above it, the lean grows to the model's top.
- **`ground: "free"`** lets the terrain shape the ground under it like rock (trees on a
  slope). **`ground: "water"`** draws its tiles as the water it stands in (the grey rocks in
  the sea, `sea_rock`, whose model brings its own foam), and **`ground: "shallow"`** as
  shallow water, one surface with the shallows round it (the one-tile grey rock drawn into
  shallow water, `shallow_rock`). **`ground: "bridge"`** draws its tiles as water at the
  level of the water beside the whole bridge, while the model stands at each tile's own
  height: see [Bridges and docks](#bridges-and-docks). **`ground: "overpass"`** lets the
  ground beside it carry on below a deck with a height of its own: see
  [Bridges with ground under them](#bridges-with-ground-under-them). Otherwise the ground
  stays level.
- **`ground: "boulder"`** raises a 2×2 rock out of the land using the same peak profile and
  stone shading as offshore outcrops. Its colour and texture follow the local cliff style.
- **`ground: "recess"`** builds a south-facing passage into the terrain mesh. The
  arch, side walls and level floor share the cliff material and darken with depth.
  The opening can widen into adjoining dry cliff faces at the same level.
  Only the loose stones at the threshold come from the object model.
- **`ground: "niche"`** and **`ground: "burrow"`** are openings the terrain cuts into a rock face, with no
  model of their own (`terrain_opening.hpp`): the square hole that a secret base can be
  made in, and the wide, rough hole down to the ground it becomes with a base in it. The rock lies smooth around it,
  and it is as deep and dark on every kind of cliff.
- **`fragments: "hide"`** draws nothing for a part found alone. Otherwise a lone part gets
  a crate by default. **`fragments: "terrain"`** leaves isolated parts in the terrain, as
  with boulder corners that also occur in cliff faces.
- **`stand_height`** is how far above its tiles' ground people stand on it, in tiles. Stairs
  stand on the foot of the cliff they climb (their metatiles are a row of its face), so
  people on them stand halfway up (`0.5`). `risers` says where the flight's steps rise, in tiles
  from the tile's south edge, and people step up there (`client/src/stair_climb.hpp`). Below zero
  they sit in it: in Lavaridge's hot spring and its sand baths, whose models hide the rest. An object
  that stands on another's tiles (a house or a sign on a raft) is drawn that much higher too.

- **`deck`** and **`objects_under`** are for an `overpass` only. `deck` says whether people stand
  on it (by default on a connected kit, and not on what stands beside it), and `objects_under`
  carries what stands on one tile of the ground beside it on under it, as a wood's trees.
- **`joins`** names a type whose connected kit this one's tile is part of, and a kit's
  **`carries`** a prop that stands on its tile: a sign on a road's deck.

A type with no `model` is drawn as a crate with a cross on each side, the size of its
footprint. Adding a model later is a one-line change. The crate is green for a type we
know (a named building) and white for `unknown` and `unknown.plant` (mostly
green pixels). Those two are marked `"identified": false`: they're the blocked metatiles
nobody has named yet. So green crates are what still needs a model, and white ones what
still needs naming. A lone part of a known object (a fragment) is green too.

**`native/data/objects_<game>.json`** maps a game's metatiles to those types. Emerald's is
`objects_bpee.json`. It supports the following entries:

- **`patterns`**: an object of several tiles, found where its whole block of metatiles is.
  `rows` go top first, with cells separated by spaces. A cell is one of:
  - hex metatile ids joined by `|` (one of them must be there);
  - `?` and ids: optional, so any metatile matches, but those ids still count as parts of
    the object;
  - `.`: any metatile.

  `piece` names the mesh of the type's props to draw. The patches that come in any size use it:
  a puddle's nine metatiles (`nw`, `n`, `ne`, `w`, `middle` ...) are each a pattern of one tile,
  walkable or not, and their meshes meet at the tiles' edges.

  Ids below `0x200` are the primary tileset's and the rest are the secondary's. Name the
  tilesets a pattern is for in `primary` and `secondary`. `mirrored: true` draws the model
  mirrored, which is how May's house is drawn from Brendan's.

  Two patterns may cover the same tile, as a raft and the house on it. The one listed first says
  what ground the tile has and how high people stand there, so what carries goes before what it
  carries. The first one also says what a lone metatile is part of, on every map. `"part": false`
  leaves that to the other pattern: `0x050` is part of a Pokémon Center, though Pacifidlog has raft
  under it. The height solver then doesn't take those metatiles for things standing in water either.

  ```json
  {"type": "tree", "primary": "gTileset_General",
   "rows": ["?1d4|1d6|1ce|1dc|1e4|1e6 ?1d5|1d7|1cf|1dd|1e5|1e7", "1dc|1e4|1e6 1dd|1e5|1e7"]},
  {"type": "pokemon_center", "primary": "gTileset_General",
   "rows": ["?048 ?049 ?04a ?04b", "050 051 052 053", "058 059 05a 05b", "?060 061 062 ?063"]}
  ```
- **`tiles`**: objects of one tile, mapped as tileset → metatile id → type. A blocked tile
  with that metatile is one.
- **`empty`**: tileset → metatile ids that draw only plain ground (open sea, grass, sand,
  paving) with nothing standing on it. A warp there (the way into Petalburg Woods is a door to
  the game) gets no door either. The game blocks some of them: the sea past a
  route's edge, the border block around a map, water by a cliff. A blocked tile with an
  empty metatile is no object, so the 3D view draws just its ground and no crate. `seed`
  leaves them out. Add a metatile here when a crate stands on tiles that show nothing.
- **`cables`**: tileset → metatile ids drawn with a cable across them. A run of them (corners count as
  touching) from one object whose model has a `cable` to another joins the two; one that leads to no
  other object, off the map's edge, goes as far as it is drawn (`ObjectMap::cables`).
- **`connection_limits`** optionally restricts which edges of a single-tile object can join
  its neighbours. Use tileset → metatile id → allowed directions. General `0x140` uses
  `"NS"` to keep the parallel fences on Route 123 separate. By default all sides can join.
- **`sways`**: how the game's tile animation sways a type's plants in the wind. `steps` are
  its frames in order, each lasting `frames` frames: how many pixels the plant's top stands
  `[east, down the screen]` of where it is upright, measured on the drawn frames. Where the
  tileset has a run of `variants` metatiles of the same plant, each a step later than the one
  before, `runs` names the first of each: Route 117's fields are laid out with them so that a
  gust passes over from the east. The 3D view leans its models by the same amounts, at the same
  pace and in the same order.
- **`overrides`**: location-based. Each override is
  `{"map": "RUSTBORO_CITY", "at": [12, 5], "type": "pokemon_center", "use": "pokemon_center.rustboro"}`:
  - `map` is a map name, without `MAP_`;
  - `at` is the object's top-left (leave it out for the whole map);
  - `type` limits it to objects of that type (leave it out for any);
  - `use` is the type to draw instead.

  The first override that fits wins, so put the ones for a place before the ones for a
  whole map. The type in `use` is a type of its own in the catalogue, usually a dotted
  variant such as `pokemon_center.rustboro`. Until it has a model it is a crate, like any other
  type.

## Trees on other ground

The General tileset's small tree is one tile wide and two tall: a crown (`0x00e`) over a trunk
(`0x017`). In a column of them each tile between has the foot of one tree and the crown of the next
(`0x0c6`). The tree stands on the tile with its foot, so a metatile that shows only a crown is
`evergreen.crown`, which draws nothing: with a tree there too, every column has one too many. What
the crown is drawn over still belongs to its tile: a cliff's foot has its height role
(`0x0ce` is `face_s`), and a fence is a `fence` (`0x040`).

Tilesets redraw it over their own ground: red
earth, water, a fence. Those are `evergreen` and `evergreen.crown` too. Map one only when the tree's own pixels are the
same and just what's behind or under it differs. A tree of another shape or colour needs its own model
(Fallarbor's, Mossdeep's and Dewford's have theirs) and stays unnamed until it has one (the pink ones on
Mt. Chimney).

## Trees behind hedges

A tree stands on a left and right trunk pair. In staggered rows the General
tileset uses `0x1f3` on the left and `0x1f2` on the right, sometimes alongside
other trunk halves. Behind Wally’s house, the lower few pixels of the trees
also show the hedge. The Petalburg patterns match those pairs under the
`0x1d4 0x1d5` canopy. The hedge itself starts on the next row.

Where something else stands in front of a tree (a row of evergreens, a roof, a wall), the metatile
below its canopy shows that and no trunk. Those trees are `tree.behind`: the same
tree in the same place. Match the canopy over the metatile in front, with
`"part": false`, and put it after the pattern of what is in front, which keeps its own object.

## Connected fences and hedges

The shared `fence` type selects Verdanturf’s white fence kit. Map a new built fence
or railing to `"fence"` in `tiles`. Keep hedges and shrubs separate. The usual
location overrides can replace the default for a map or an individual placement.
A town whose tileset draws its own fence gets its own type: Rustboro's wrought iron
railing is `fence.rustboro`, the blue railing of Lilycove's tileset `fence.lilycove` and the
log fence of Mauville's `fence.mauville`. Fences join only fences of the same type.

The independent `hedge` type selects Petalburg’s clipped hedge kit. Use it for
blocked sections of continuous garden hedges. Leave isolated shrubs, tree tiles
and the walkable top edges of hedges out of this mapping. Petalburg’s vertical
sections (`0x24c`, `0x266`) and south end (`0x254`) have direction limits so
the parallel rows beside the Gym stay separate. Only the row by the sign turns.

A pattern for a connected kit places one piece per cell in its rectangle.
Use exact rows for continuous runs hidden by other objects. In Petalburg the
corners on both sides of a roof identify the hedge behind the house. The
same roof tiles without the corners still draw just the house.

With a `kit` model, each single-tile placement joins adjacent
placements of the same type after overrides, provided both edges allow the join.
Only placed objects count, so walkable gaps stay open. Each kit is centred on the
tile without jitter and has six named meshes. Model `single` with both ends closed,
`end` facing east, `straight` east–west, `corner` east–north, `tee` east–north–west
and `cross` in all four directions. The view rotates each piece to fit and batches
instances by mesh. Keep matching rail profiles at the tile boundaries. A `planks`
model is drawn as one mesh per tile instead, `across`: modelled for a run east to west and
turned a quarter where the run through the tile is longer north to south, it is
`<across>_<edges>`, the edges where the kit stops (n, e, s, w as modelled, before the turn,
in that order), or `<across>` alone where it stops nowhere. `waterline` names the same set
laid at the water's surface under a bridge. A mesh the kit lacks is simply not drawn.

## Bridges and docks

The `bridge` type is any wooden walkway over water: Route 104's dock by Mr. Briney's
cottage and the bridge over the pond further north are mapped to it so far. The game draws
them two ways. The dock's planks are walkable ground (`MB_NORMAL`) as high as the land, with
the sea below them; the pond bridge's are pond water (`MB_REFLECTION_UNDER_BRIDGE`) at the
land's level, walked on at one elevation and surfed under at another. With
`ground: "bridge"` both come out the same: water under every tile, as low as the lowest
water beside the bridge (the sea under the dock, the pond itself under the bridge), and the
deck at the tile's own height, people `stand_height` higher on its planks. Where people can't
stand (the dock's tip, blocked water), the deck is as high as the tiles next to it that
they can. A surfing player isn't raised onto the deck and passes under it.

Its model is `planks`, one mesh per tile, `across`,
instead of the six pieces: laid across the bridge's run (the longer of its row and column
through the tile; north to south on a tie), and picked by the edges where the bridge stops,
so the sides get side boards, nails and posts and the ends a side board and no post.
A pattern's `piece` picks a variant (`planks_half_<edges>`): the dock's tip is half a tile, one
plank, so the dock has seven planks as in the game. `waterline` (`ripples`) lays the same
tile's weed and foam at the surface of the water under it, wherever that lies. A bridge whose
deck is less than `low_clearance` tiles over its water (the pond bridge, at the land's level)
gets `across_low` (`planks_low`) instead: no posts and no ripples.

A dock's planks also cover the edge of the land it starts from. Where a coastal cliff meets a
bridge on both sides, facing the same way, it runs on under the planks instead of water
(`carry_cliffs`, `native/src/terrain_plan.cpp`), and the planks there have no posts. For that,
the cliff's metatiles right beside the dock need their role in `tools/heights/roles_bpee.json`
(Route 104's `0x32F` and `0x277` are `face_w`), and the planks on it a `lip` toward them, so
that they stay level with the land.

To give another bridge or dock this look, map its metatiles to `bridge` with a one-cell
pattern (walkable tiles need a pattern: `tiles` only names blocked ones). A bridge that should
look different is a `bridge.<name>` type with its own kit.

## Rafts and floating logs

Pacifidlog's `raft` is a `planks` model over water like a bridge, and always a tile's own mesh
(`turned: false`), since its reeds lie east to west everywhere. The town is as high as
the sea to the terrain, so the tiles are water and `stand_height` lifts people and houses onto the
deck. The house and the Pokémon Center cover some of the raft's tiles, so those ids are `raft`
patterns too, listed before them. The Center's model is a row deeper than its drawing. The raft
there is the `under` piece, which only reaches the Center's back wall.

`logs` are the walkways between the rafts. The game swaps a log's metatiles as the player walks
(`PacifidlogBridgePerStepCallback`: afloat, awash for eight frames, sunk). All of them are the same
`logs` object here, because the type has a **`logs`** model: the client moves it under the player itself
([godot-client.md](godot-client.md#floating-logs)). Its fields:

- `offsets`: how far each log lies from the middle, across, in tiles. Each is a body of its own.
- `girth`: a log's radius.
- `sink`: how far the player pushes a log down, in tiles, from its `stand_height`.
- `tilt`: how steeply it tilts under them at its end.
- `bob` and `damping`: how many times a second it bobs, and how soon that dies down (0 to 1).

## Steam

`steam` is a puff of steam over a tile, a pattern per metatile that the game animates one on
(Lavaridge's `0x2b9` to `0x2bc`). Its `piece` says where it comes up from, the ground or the hot
spring's water, and which half of the puffs it rises with: the tileset animates two sets of tiles
half a turn apart. `steam.gdshader` moves it, at the game's pace ([godot-client.md](godot-client.md#water-in-models)).

## Bridges with ground under them

`bridge.logs` is the log bridge of Routes 119 and 120: it crosses a gorge, and people walk or
surf below it. (Route 114's, over its lake, is drawn the same, but nobody passes under it.) The game says so with an elevation, 15 (`ELEVATION_MULTI_LEVEL`), on the tiles
that are both crossed and passed under; its metatiles say nothing of what they cover. So for
a type with `ground: "overpass"`, `tools/heights/overpasses.py` works out two things, which
`heights_bpee.json` holds as `decks` ([height-solver.md](height-solver.md)):

- **The ground under each tile** is that of the nearest tile the bridge doesn't cover, across
  its shorter way: the river, its banks and the path carry on from beside it. The solver, the
  ground classes and the 3D view (`WorldPlan::under_decks`) all work on the map with those
  tiles in the bridge's place.
- **The deck's height** is that of the land at the bridge's ends, which the solver keeps level
  with each other, or `deck_height` tiles above it. The metatiles with the piece `ramp` lead
  from an end up to such a deck, evenly.

A person on a tile of two levels is under the bridge if their level (`ObjectInfo::level`: the
elevation they came from) is that of the ground there, and on it otherwise
(`WorldPlan::Deck`). Nobody passes under its other tiles. The deck hides who is under it, as in
the game.

The kit (`log_bridge.py`) is one mesh of logs per tile, `across` as above. `bridge.shadow` is
the same without a model, for a tile of plain water the game draws under a bridge's edge
(Route 120), which would otherwise be solved and drawn as ground of its own.

`bridge.cycling` is Route 110's Cycling Road (`cycling_road.py`). The map is level, so how high
it stands is ours to say: two tiles, room for a person below. Its tileset draws which way the
road goes, so its kit isn't turned with the run (`"turned": false`): the lines along it are the
default or the piece `east`. What the game draws round the deck is part of the bridge but not
of the kit people stand on: `bridge.cycling.side` (rails and the deck's side, which the
kit has already) isn't drawn, and `bridge.cycling.pillar` hangs a pillar from the deck's edge. The
sign on its wide part is a tile of its own type, `bridge.cycling.sign`, by a location override:
`joins` makes it part of the road's kit, and the model `carries` the sign.

`bridge.rail` is the white rail over Route 119's pools that only an Acro Bike can ride
(`acro_rail.py`). Its metatiles are drawn over water and say nothing of a height, so it is an
overpass too: its deck is level with the banks, and the water carries on under it. Each tile's
metatile says which way its rail runs, so it is no kit or planks and says `"deck": true`.

Fortree City's houses and bridges are up in the trees in the same way, two tiles over a town
that is one level (`fortree.py`, `rope_bridge.py`). Its metatiles are drawn over trees or grass and
say nothing of a height, so they have no roles for the solver.

- `treehouse.platform` is a pattern per row of the platform (`back`, `middle`, `front`), since the
  front is one or two tiles deep. It is no kit or planks, so it says `"deck": true`.
- `treehouse` is the house on it, placed by its door (`0x235`), the one tile all six share.
- `treehouse.ladder` is the pattern of the ladder's two tiles, with the piece `ramp`. The house
  that has none is reached over its bridges.
- `bridge.rope` is the bridge between them. The game lowers the tile a person stands on by
  changing its metatile (`FortreeBridgePerStepCallback`: `0x24f` for `0x24e` and `0x257` for
  `0x256`), so those have a pattern with the piece `low`, whose slats hang a little lower.
  They are never in the map's file, only in the game's memory.
- `tree.fortree` is the giant tree the houses are built in, standing on its own: `tall` where the
  map shows its trunk and `low` where only its crown shows over the wood.

To map another one, give its metatiles patterns of such a type, all of the bridge's, also the
ones at its ends that nobody passes under, regenerate the heights and look at the map
(`--render-maps`): a cliff or river metatile beside it that lacks its role ties the gorge to
its banks.

## Finding objects

`emerald::ObjectMap` (`native/src/objects.hpp`) reads both files. They are compiled into
the bridge, and `Game::of(data).objects` gives the game's tables. `find(grid, map, margin)`
returns the objects in the map buffer and in the border past it:

1. Whole patterns first, wherever every required cell matches. Patterns may overlap; the
   trees of a packed forest do.
2. Then every blocked tile not covered by a whole pattern: a `tiles` entry is an object of
   one tile, and a pattern's part on its own is a *fragment* (a forest's edge past its
   trunks, or a building cut off at the map's edge).
3. Then the overrides for `map`, for objects whose top-left is on that map. Objects in the
   margin of a connected map take that map's overrides once you are on it.

Each `ObjectInstance` has its type, its footprint (`x`, `y`, `width`, `height`, in map
coordinates), `mirrored`, `fragment`, and `mapped`, its type before the override.
`part(grid, bx, by)` says which type a tile's metatile is a part of. The 2D view uses it to
colour trees and flower beds, and the ledge finder uses it to skip trees.

The 3D view (`client/src/world_view_3d.cpp`) places each object's model, or a crate the
size of its footprint. The tiles under an object stay level on the terrain, or are shaped
under a `free` type. Blocked tiles with no object are rock.

## Naming more objects

`python3 tools/heights/objects.py seed ../pokeemerald` adds the blocked metatiles of outdoor
maps that no pattern or tile entry names, as `unknown` or `unknown.plant`. It leaves out
cliff roles, waterfalls, ledge corners and anything drawn mostly in its style's cliff colours. To name an
object:

1. Add its type to the catalogue, with or without a model.
2. Write a pattern for it, or give its tiles the type. A pattern's tiles are drawn level, those
   in its `?` cells too, so leave out a row of roof that is drawn on the cliff behind a building
   (Lilycove's and Sootopolis's houses): the cliff then carries on there.
3. Remove its metatiles from `tiles`.

The map viewer's metatile ids layer shows which ids an object is drawn with. The bridge's
data tests check that every type a table names is in the catalogue, and the real-ROM tests
check Littleroot's and Oldale's objects against the decomp (doors from the warps, signs
from the bg_events).
