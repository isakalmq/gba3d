# Height solver

The 3D view needs to know how high every tile stands. The game doesn't say: its
elevation layer is for collision, and a cliff drawn three tiles tall is often a single
elevation step. What the GBA does show is drawn faces: rows of rock that rise as you go
north, side faces, waterfalls, ledges. The solver reads those from the metatiles and
works out heights that fit them, as one optimisation over the whole map.

The solver is in `tools/heights/` (Python, needs scipy). It runs ahead of time:
`export.py` solves every outdoor map and writes `native/data/heights_bpee.json`, which is
compiled into the bridge (`emerald::Heights`) and raises the 3D view's ground (see
[Exported heights](#exported-heights)).

```bash
pip install scipy
python3 tools/heights/heights.py --decomp ../pokeemerald --map ROUTE114   # a pret checkout
python3 tools/heights/heights.py --rom emerald.gba --map ROUTE114
python3 -m unittest discover -s tools/heights
```

It prints the heights in half-steps (0-9, then a-z) and every constraint it had to bend.

## Units

Heights are whole **half-steps**. One step (one row of cliff face) is 2; a ledge is at
most 1. Height 0 is the lowest ground on the map.

## Roles

Each metatile gets a **role**, a statement about the tiles beside it. A role says, per
edge, what `h(neighbour) - h(tile)` is: a hard range plus a preferred value.

| Role | Edge | Hard range | Prefers | Meaning |
|---|---|---|---|---|
| `flat`, `water` | | | | no claim |
| `face_s` | N | 2 | | a row of a south-facing cliff face: the tile north of it is one step up |
| `door_s` | N | 2 | | a door or cave mouth in a south face: heights treat it as `face_s`, but the player walks into it (the client will let them through) |
| `face_e`, `face_w` | W, E | ≥ 2 | 2 | a side face looking east (high ground west) or west: one step, more if the map needs it |
| `lip_n`, `lip_e`, `lip_s`, `lip_w` | that way | ≤ -2 | -2 | the top of a drop you can't see the face of: at least a step down |
| `bank_n` | | | | the brown line where a lawn ends to the north. The game draws the same line above water and above lower ground, so what lies there decides (`roles.over`): over water the tile is `flat`, a bank level with it, else `lip_n` |
| `ledge_n`, `ledge_e`, `ledge_s`, `ledge_w` | that way | -2 to 0 | -1 | a ledge: half a step down; none (a mound), or a full step where it continues a cliff (Route 115) |
| `corner_in_ne`, `_nw`, `_se`, `_sw` | all four | 0 or higher toward the high ground (more than 2 is `corner.steep`), 0 or lower away | 2 toward, 0 away | an inner corner: the cliff bends around low ground, high ground beside it on two sides |
| `corner_out_ne`, `_nw`, `_se`, `_sw` | all four | 0 or higher toward the high ground (more than 2 is `corner.steep`), 0 or lower away | 0 | a plateau's own corner: high ground only diagonally behind it |

Roles combine with `+` (`ledge_s+ledge_e` for a ledge's corner). A tile with no role is
**unknown**: its height is inferred from the tiles around it.

Decisions so far:

- **Side faces: one column per step.** Two columns of side face (Fallarbor 0x270 twice)
  rise two steps.
- **Plateau edges are flat.** The walkable edge tile drawn above a face (Fallarbor
  0x31E) stays at the plateau's height; it gets no role and defaults to flat.
- **Cliff corners have their own roles.** Combining face roles would be wrong:
  `face_s+face_e` says the tiles north *and* west are a step up. A corner is named for the
  diagonal that points into the high ground, and is inner or outer:
  - **Inner** (`corner_in_*`): the cliff bends around low ground, and the high ground is
    beside the tile on two sides, a step up, as above a south face. High ground north
    and east is `corner_in_ne`.
  - **Outer** (`corner_out_*`): a plateau's own corner. Its neighbours are the feet of
    the two faces and the low ground, all level with it; the plateau only touches it
    diagonally. A plateau's south-east corner is `corner_out_nw`.

  Neither sets the heights around it (the faces do); a corner allows the neighbours
  on its high side a step up (more only if it must, at a cost: `corner.steep`, a rock two
  steps tall), those on its low side any drop (the diagonal edge
  of a plateau three steps high, Route 113 at 87,0), and stands at the foot. A corner several tiles big (where faces two steps
  high meet) steps across its tiles. Corner bends aren't reported.

A face tile stands at the foot of its rise. A south face two rows tall over ground at 0
is rows at 0 and 2, with the top at 4.

### The role table

`tools/heights/roles_bpee.json`, written by hand. A secondary tileset can have its own copy of a
cliff metatile, for example in a bridge's shadow (Fortree's 0x2BB and 0x2C3 are General's 0x17A).
Give the copy the same role, or the cliff stops there. The same goes for water drawn with a bank
(`water_ledges` in the tile table). Lookup, most specific first:

1. `maps.<MAP>.tiles["x,y"]`: one tile on one map.
2. `maps.<MAP>.metatiles["0x17A"]`: a metatile on one map (for metatiles that mean
   different things on different maps).
3. `rocks` describes which metatiles can form an outcrop and which behaviours
   count as shallow water. A local mass touching a beach keeps its land roles.
   A closed rock against that mass can still stand in the sea when the
   entire outline is visible locally and both sides of each join agree.
   For each connected set of maps, `tools/heights/patterns.py` follows the actual
   connection offsets and joins pieces whose facing edges are both open. A lip
   or face closes one side and an outer corner closes two. An override on any
   piece withdraws its formation from automatic classification.

   Outlines exposed to the sea form tier zero. A breadth-first traversal from
   those outlines counts how many boundaries separate each interior outline
   from the shore. Each additional boundary raises the surface one step. The
   central ridge on Route 105 is one example. The traversal crosses map seams,
   so a ridge that continues on another layout keeps its elevation. Touching
   shoreline outlines stay separate unless they share an enclosed ridge.
   A single-map preview can only use the neighbours included in that preview.
4. With `water_objects` enabled, the object table supplies the footprints of objects
   with `ground: "water"`. Their pieces count as water for formation detection, including
   pieces at a map boundary. Matching adjacent cells within the same pattern get
   `water.level` terms, even across a map connection. The term has ordinary hard
   weight when choosing a map shift and full footprint weight when reshaping a map.
5. `tilesets.<tileset symbol>["0x269"]`: the tileset's meaning, keyed by the tileset's
   symbol (`gTileset_Fallarbor`). Metatile ids are the game's: in Emerald 0x200 and up are
   the secondary tileset's (the game's tile table, `native/data/tiles_bpee.json`, says
   where).
6. `behaviors.<MB_...>`: a role by behavior. Then the role of the behavior's class in the
   game's tile table ([game-data.md](game-data.md)): a ledge class gives the ledge's role
   (`MB_JUMP_SOUTH` is `ledge_s`), `waterfall` gives `face_s`. Emerald's table needs no
   `behaviors` of its own.
7. Otherwise by collision: walkable is `flat`, surfable is `water`, blocked is unknown.

A role of `""` forces unknown. Only blocked tiles that draw a face need entries; open
ground is flat by default. The roles themselves (what `face_s` claims) are in code and
are the same for every Pokémon game. Another game supplies its own table.

## Terms

Every pair of neighbouring tiles becomes terms: a wanted range for the difference, and a
cost per half-step outside it.

- If either tile has a claim on the shared edge, each claim becomes a hard term (its
  range) and, unless the range is a single value, a soft term (its preferred value).
  Some pairs of claims disagree but are fine on a map, and are sorted out first:
  - a lip beside a corner's low side (`lip_n` south of `corner_out_ne`: lower ground
    north of a cliff top): the lip's drop wins, and the corner's claim gives way.
  - both say the other side is up and can't both hold: a ridge whose top is the edge
    between them. Side faces back to back (`face_w` then `face_e`), or a face beside a
    corner's high side (`face_w` then `corner_in_nw`: on Route 105, the top of an east
    face starting right beside a west face). Both say the other side is down: two cliff
    tops with the drop between them (`lip_e` then `lip_w`). Either way those claims go,
    and the two tiles prefer to be level (`ridge`, soft).

  No pair of roles clashes on its own any more (`test_heights.py` checks every pair).
- Otherwise, if both tiles have roles, they're equal (hard, `flat`).
- Otherwise one is unknown: `smooth` (equal, cheap), `smooth.hidden` (two unknowns
  more than half a step apart) and `smooth.max` (never more than a step, hard).

One more set of terms joins tiles that aren't neighbours: **the ground below a ledge is
level** (`ledge.level`). Ledge tiles that touch and share a drop direction are one ledge,
and a corner piece (`ledge_s+ledge_e`) joins its two runs. The tiles the ledge drops onto,
its feet, are tied level where they touch each other, diagonally too, as they do around
a corner (Route 113 at 59,15). Feet that don't touch aren't tied: in a staircase (Route
112) a run turns a corner onto a terrace that the next column of the same ledge drops
from again. A foot that makes a claim of its own about the ledge (the lip of a rock the
ledge runs into) is left out. Flat feet are level anyway; this ties trees and water
among them, so a ledge drops half a step all along or nowhere.

A shelf has a one-step drop to the water along every exposed side inside the map
(`rock.shore`). This keeps a distant seam from pulling a rock several steps above
the local sea. Inside a formation, `rock.tier` fixes the difference between
adjacent tiles at the difference between their tiers. Touching shelves share the same
base elevation even when the mesh cuts a channel between them.

The solver also ties **the water around a formation** (`pattern.level`): the tiles around
a rock, diagonals too, that make no claims (water, flat ground, unknown) are tied level.
Rocks in a row touch corner to corner and wall off pools of sea (Route 124); without it
each pool could float to a level of its own, and the maps around would bend to fit.

**Bridges people also pass under** (Routes 119 and 120, Fortree's with its tree houses) are left out: the solver works on the
map laid open, with the ground beside a bridge carried on under it
([objects.md](objects.md#bridges-with-ground-under-them), `overpasses.py`). The tiles people
step onto a bridge from, its ends, are tied level (`deck.level`), since a deck is flat.

Hard terms have a cost too, a large one, so a contradictory map still solves and the
report says where it broke.

## Costs

Per half-step bent, cheapest first:

| Term | Cost | Bending it means |
|---|---|---|
| `smooth` | 1 | an unknown tile differs from a neighbour (the slope under a tree) |
| `smooth.hidden` | 5 | a full step between two unknowns (a cliff hidden in trees) |
| `ledge.prefer` | 20 | a ledge drops 0 (drawn as a mound) or a full step |
| `ledge.level` | 500 | the ground below one ledge isn't all level |
| `deck.level` | 500 | the land at a bridge's ends isn't all level |
| `pattern.level` | 500 | the ground around a formation isn't all level |
| `lip.prefer` | 50 | a drop of unknown size is more than one step |
| `side.prefer` | 100 | a side face rises more than one step (a steeper hill) |
| `corner.steep` | 100 | a corner's high side is more than one step up |
| `ridge` | 100 | the two sides of a ridge (claims that each say the other side is up, or down) aren't level |
| hard | 10 000 | a contradiction: a face, a flat, a ledge's or lip's range |
| `water.level` | 1 000 000 | one water object spans different water elevations |

Ordinary edge costs are multiplied by 4 for each of its two tiles the player can be on
(walkable, surfable, or a ledge). Whatever has to give way does so where nobody walks if
the map allows it. A tiny cost per half-step of height keeps unconstrained ground low.

## Solving

Minimising a sum of these costs is a linear program whose constraints are all
differences between two heights. The optimum of such a program is a whole number of
half-steps without integer solving (the constraint matrix is totally unimodular), so the
prototype uses scipy's simplex (HiGHS) and checks the result is whole. A 40×80 route
solves in well under a second. A port to the client would use a min-cost-flow solver
instead.

The result is a height per tile and a list of **bends**: every term that isn't met, with
its tiles, how far off it is and what it cost (`smooth` bends aren't listed). Bends are
the review list: each is a missing role, a wrong role, or a real contradiction that
needs a map override.

## Exported heights

```bash
python3 tools/heights/export.py ../pokeemerald      # -> native/data/heights_bpee.json
```

`export.py` solves every outdoor map of a pokeemerald checkout (towns, cities, routes,
ocean routes, underwater) with `roles_bpee.json` and writes one height per tile. Rerun
it after changing roles or the solver, and commit the result with them; never edit the
file by hand. The first run takes about a minute. Solutions are kept in
`build/height-solutions`, so a rerun after an edit solves only the maps it touched, in about
10 seconds; `--fresh` (which `make check-data` uses) solves them all.

**Seams.** Maps that touch (their `map.json` connections up, down, left and right; not
dive or emerge) agree where the player walks from one into the next: from Route 101, the
edge of Littleroot Town stands where Route 101 meets it. A seam edge gets the same terms
as an edge inside a map. Heights don't need to agree across the whole overworld, only
between neighbours, since the view only ever shows a map and the edges of those next to
it. So each map keeps a scale of its own (its lowest tile at 0), and each connection a
*shift*: the half-steps to add to the other map's heights to see them from this one.
`solve_joined` finds them in three passes:

1. each map is solved on its own;
2. each pair of neighbours gets the shift that bends the terms on its seam edges least;
3. twice over, each map is solved again with its neighbours' tiles across its seams held
   where they are (shifted into its scale), so it can reshape to fit them, and its pairs'
   shifts are found again. Seam terms cost at most `SEAM_CAP` here, half a hard term: a
   map gives way where that's cheap (a ledge drops nothing, unknown ground rises or falls)
   but never breaks its own hard rules to fit a neighbour, which may be the one that's
   wrong.

Maps that form a loop whose heights don't add up (Littleroot, Oldale, Petalburg and the
routes between them; the mountains around Fallarbor) are no trouble: going round the loop
the shifts just don't sum to zero. What can still be off is a seam whose two sides
disagree in shape, not just in level. The export lists the hard seam bends (`-v` lists
all), with both maps' tiles. Most are in maps whose tilesets have no roles yet.

Warps don't join maps: a building or a cave has a scale of its own, and indoor maps get
no heights at all for now.

**The file.** For each map, by the name `bpee.json` gives it (`ROUTE101`): its size, a
row of digits per tile row (`0-9`, `a-z`, `A-Z`: up to 61 half-steps) and its
connections, each with its shift, so a lookup past the map's edge can read the next map,
as the game's map buffer does. `emerald::Heights::at(map, x, y)` does that lookup and
gives the answer in `map`'s scale. The 3D view draws each map in its own scale: when the
player crosses into the next map, the ground, the people and the camera all move to the
new scale in the same frame, so nothing visibly jumps.

**Surface roles.** The solver also exports the footprint of the cliff artwork.
Each digit of `surface_rows` represents ordinary ground (0), a face (1), a lip
(2), a corner (3) or a blocked tile without a role (4). Maps without cliffs omit these rows.
`Heights::surface_at` follows the same map connections as heights. A connection's
vertical shift leaves the role unchanged. Two successive face rows describe one
wall even when their solved elevations happen to match. `tools/heights/roles.py`
is the one place that takes a role's name apart, and `RoleTable.water` the one
that says which tiles are water.

**Terrain styles and colours.** The file also says how each tile's rock looks, so the 3D
view can draw mountains of different kinds. `tools/heights/styles_bpee.json` (edited by
hand) names the styles and gives each a shape and a few numbers:

| shape | looks like | Emerald |
|---|---|---|
| `creased` | rock with crevices running down it | the general mountains and the ash cliffs on Routes 114 and 115 |
| `strata` | horizontal bands across raised vertical ribs | Fallarbor's and Route 114's layered cliffs |
| `rounded` | soft lumps | the ash-covered hills around Route 113 |
| `jagged` | sharp ridges and deep crevices | Lavaridge and Mt Chimney |
| `smooth` | streaks falling down it | waterfalls |

`steepness` is how sharply a slope turns from its foot to its top, `relief` how far the
shape pushes the surface, `detail` how fine its crevices are and `bands` how many dark bands
a layered cliff tile has. Which style a tile gets: the map's own overrides (a tile, then a metatile),
then the tile's behaviour (`MB_WATERFALL`), then its tileset's metatile ranges, then the
tileset's default, then the table's default. A new kind of mountain is a new entry here;
a second game gets its own table.

Colours come from the game's graphics (`tilegfx.py` reads the decomp's tiles and
palettes): for each style, the pixels of its cliff metatiles (the `face_`, `side_`,
`corner_`, `lip_` and `door_` roles), grass and water left out, give its `crease` (the
darkest), `face` (the upper middle), `lip` (the brightest) and `top` (the commonest lip
colour). Styles can pool their samples via `palette`, so the creased ash cliffs and
rounded offshore rocks share colours while keeping their own profiles. Each style can
override individual colours with `colors` (`limestone`, the white crater of Sootopolis and
Route 126, and `limestone.shade`, the dark inside of its hole). Every tile also gets a ground
colour, its metatile's commonest pixel; blocked tiles without a cliff role (trees,
rocks) take the commonest colour of the walkable ground around them, so the terrain under
a forest reads as grass. A map stores its ground colours as a palette of up to 62 and a
digit per tile. `Heights::style_at` and `Heights::ground_at` look them up, across
connections as `at` does.

**Objects.** A blocked tile is rock, for the terrain to shape, unless an object stands on
it: a tree, a fence or a building, found by its metatiles (`native/data/objects_bpee.json`;
see [objects.md](objects.md)). The view finds objects in the map buffer itself, so the
heights file doesn't carry them.

**Bridges.** `decks` lists the tiles of the bridges people also pass under, each with its
deck's height, the tile whose metatile lies under it and, on a ramp, its slope. Everything else in the file is of the
ground below. `Heights::deck_at` looks one up.

**Ground classes.** What the ground is, per quarter tile (8x8 pixels): `grass`,
`grass.tall`, `grass.turf` (Verdanturf's thick grass), `grass.path` (the pale grass paths of routes and Oldale), `path` (the
pale paved paths of cities), `path.dirt`, `earth`, `sand`, `rock`, `ash`, the pavings
(`paving.cobble`, `paving.slab`, `paving.brick`, `paving.tile`, Slateport's pale
`paving.cobble.pale` and `paving.slab.pale`, and Lilycove's `paving.tile.beige`), wood
(`wood.deck`, `wood.log`, `wood.bridge`), the white crater's `rock.pale` and the `chasm` its hole is
from above, water and so on (`tools/heights/grounds_bpee.json`, which
lists them with a plain colour each). A dotted name belongs to a family (`paving`), for
a view without a look for the exact class. Most outdoor ground is `MB_NORMAL`, so the
game doesn't say: the table gives each metatile a class, or one per quarter
(`[nw, ne, sw, se]`) for the metatiles where two grounds meet, so a path's edge lies where
the game draws it. How a 3D view draws the meeting of two classes is up to the view.

- `python3 tools/heights/grounds.py seed ../pokeemerald` fills in the walkable metatiles
  of outdoor maps the table doesn't list: by behaviour where the game has a word for it
  (tall grass, sand, water, bridges), else each quarter as the class of the most alike
  quarter of the table's `examples` (which colours it has, and how much of each; an example can
  be one quarter of a metatile, `"gTileset_X 0x269 nw"`). Only
  what's drawn under people counts: both layers of a "covered" metatile, else the lower
  one (a tree's crown or a roof's eaves drawn over people aren't ground). A quarter too
  unlike every example stays unknown (`null`). Edit the guesses by hand; seeding keeps
  what's there.
- `covered` means something stands on the ground. Covered quarters, blocked tiles (buildings,
  rock), cliffs (tiles with a face's or a corner's role; a lip keeps the
  class of its metatile, the ground on top) and unknown quarters take
  the ground around them (`grounds.resolve`): in rings outward from the known quarters,
  each the commonest class among its neighbours at the same solved elevation.
  The same restriction applies when the view fills its border and carries land onto
  shoreline water. The `maps` section can override a tileset entry by metatile id
  or range, using the same range syntax as terrain styles. Dry stone banks and
  isolated cliff faces with no same-level sample use the map override if
  supplied, otherwise plain rock. The `blocked` section says what a map's blocked tiles
  stand on where that guess is wrong: the lawn behind a building with a path to its door.
  Water (`fill_last`) only fills what land can't reach, so a tree by a pond stands on the
  grass behind it.
- A fence shows the ground it stands on between its bars: it is drawn on its metatile's upper
  layer, over the ground on the lower one. So blocked tiles whose object is of a family in
  `see_through` take the class of the walkable ground with the same 8x8 drawing, quarter by
  quarter, and the ground's outline where two meet under the fence (`edges.Outlines.behind`).
- A tree is painted over the ground it stands on, which shows round its foot and crown. So a tree
  takes the ground of `grows_on` (lawn, pale grass, ash) whose colour shows most in each quarter of
  its metatile, or in the whole of it where leaves fill the quarter, not the street beside it
  (`edges.Outlines.around`). A few pixels can't tell one kind of grass from another, so a tree in
  thick, long or tall grass keeps the kind around it (`grounds.under_trees`). Where the artwork
  misleads, list the tree's metatile in `tilesets`: the evergreens on Mt. Chimney's slope keep a few
  pixels of lawn.
- An entry in `blocked` wins over both. The map viewer fills fences and trees
  from their surroundings.

The export writes each map's resolved classes in `ground_class_rows` (a digit per
quarter, twice the map's size each way) and the classes in `ground_classes`;
`Heights::ground_class_at` looks them up across connections, in quarter coordinates. Each
class says whether it fills last (`fill_last`, water) or is no ground at all (`unknown`:
`covered`, `none`), so the bridge's `fill_ground` can fill the same way past a map's edge,
where no map is connected and the game draws its border block (Littleroot's border forest):
the 3D view gives that the ground around it, the town's grass, with the trees on top. The
map viewer's **Ground class** layer shows them (faint: filled in), and hovering a tile
lists its four quarters'.

### Ground outlines

A class per quarter tile can't say that a path stops two pixels inside its tile, or how its
corner is rounded. So where the artwork of a tile shows two grounds meeting, the export also
writes an *outline* (`tools/heights/edges.py`): a class for each of the tile's 16x16 pixels
(`ground_outlines`, each different one once, and each map's `outline_rows`).
`Heights::outline_at` finds a tile's.

`edges` in `grounds_bpee.json` says which classes have outlines, and against what: the metatiles
of `sand`, `grass.path`, `paving.cobble`, `paving.brick` and Slateport's pavings can show `grass`, and the Battle
Frontier's blue squares the pale octagons round them. Rustboro's silver paths meet
herringbone paving in the city and grass at the south entrance. Their gold corner pixels
count as paving through `fades`. The outer ground is found by its colour (its
`examples`' commonest pixel), joined to the tile's side in a patch of at least four pixels. The
rim the game draws belongs to the inner ground, and so do lone specks of the outer colour on it. Small
marks the outer ground has of its own (the ash soil's dashes) belong to that. A ground whose edge
fades out in dots of another colour names the colour in `fades`, and it counts as outside too:
Fallarbor's dug fields lie a strip of three pixels apart, half of them such dots.

The artwork also says what lies past the tile's side: a sign beside the edge of a path stands on
the lawn the path ends in, so the export fills its ground with lawn (`edges.outer_sides`,
`grounds.beside_edges`). The map viewer has no tile graphics to tell it, and fills such a tile from the quarters alone.

A cliff's face is drawn down to its tile's south side, so the pixel or two of lawn the artwork keeps at
the edge of a path hardly shows there. In 3D it would be a strip of grass along the rock, or a whole
tile of it under a flight of steps. So under a cliff's foot the path's ground runs on to the rock
(`edges.run_on`), under a corner of the rock only in the half it stands along. Beside a cliff's west or
east side the strip is drawn wider, and the wall's own tile keeps it as the ground at its foot.
Quarters the table leaves out, because a path's edge runs through them, take what the outline
says they mostly are (`Outlines.drawn`).

To give another pair of grounds the game's shape:

1. Add the pair to `edges` in `grounds_bpee.json`, and an example of the outer ground if it has
   none, and rerun `export.py`.
2. Give the inner ground's look an `edges` entry in `native/data/ground_looks.json`, by the other
   class, its family or `*`, with the colours of its rim (above 1 for a lighter one). Without one the two still blend. With
   one but no outlines, the line follows the quarter tiles, its corners slightly rounded.

The 3D view draws the line in the terrain's shader, so it needs no code per pair.

### Terrain in the 3D view

**In the 3D view.** `WorldView3D` uses the solved heights when the current map has them
(and its size matches the buffer's): a tile's ground stands half a unit per half-step,
so a cliff is one tile tall. People and the camera follow the ground, blended between
tiles while they move. Maps without heights still use the game's elevation and boxes.

The ground is one mesh, made on the fly by `emerald::build_terrain` (`native/src/terrain.hpp`,
no Godot in it) each time the view rebuilds the map.

What each tile is gets decided first, in one place: `emerald::classify_terrain`
(`native/src/terrain_plan.hpp`) turns what is known of every tile (its height, collision,
behavior class, object, coastal and sea rock data) into a `TerrainTile` with one `Surface`:
floor, slope, bank, recess, boulder, outcrop, shelf, landing, water or shoulder. A bank also
has the level of its foot and what it meets there (ground, stone, wet stone or water), and
`pinned` marks tiles whose outline must not move. It decides the banks of the water around
the terrain (`ShoreCell`) and the ground class of every quarter at the same time. The stages
below, and the water, only read that. To change what counts as a wet bank or a rock in the
sea, change it there; `native/tests/terrain_plan_tests.cpp` has a small map for each rule.

The mesh is then shaped like this:

- tiles people stand on (and signs, ledges, houses' plots) are level quads at their height;
  so are the tiles under an object ([objects.md](objects.md)); one without a model yet gets a
  white crate with a cross on each side, the size of its footprint;
- so are blocked tiles whose role is plain ground (`flat` in the role table): the tops of
  cliffs people can't climb are as level as the ground they walk on. A lawn stays level up to its
  lip. Bare rock (a ground class whose look is `stone`) rounds off at its lip instead, so that
  someone standing right behind it shows in the view from the south. Trees on a lawn's lip don't
  change that;
- other blocked tiles (rock, waterfalls) and what stands on free ground (trees) are *slopes*: each
  corner takes the highest tile meeting there, and the tile blends between its corners along its style's steepness, so
  a cliff face rises across the blocked tile below the higher ground, where the GBA draws
  its rock, and a mountain of many blocked tiles becomes one hill.
  On mapped inland cliffs, a level floor anchors the shared corner. Inside
  a receding ridge without a floor, the four surrounding heights are averaged
  so a blocked lip cannot project a row of false shelves. Receding rock
  slopes spread the rise across the tile, easing to a flat tangent at both
  ends. A blocked lip carrying part of a slope uses the same material
  blending as the face. Relief fades on slopes that turn away from the camera.
  The outline of a rock's far side runs from the corner tile of one tier to the corner of the next
  (`between_far_corners`). Where they touch, the rock is as high as the lower tier's top, though
  the ground beyond meets there too: brought down to it, the outline would have a notch.
- a floor that drops to the north has no face in the artwork, only its lip. The mesh stands a
  narrow slope behind it, in the last third of the lower tile (`terrain_lips.hpp`). The lip hides
  it from the game's view; without it the edge would cut notches into the faces beside it. The
  lip's edge shows the cliff's rock all along, as the line in the artwork does, also where trees
  stand on the lower ground (`lip_over_ground`).
- the mesh follows the outline of the shelves, on land and over water alike
  (`terrain_contours.hpp`). Only on level ground does the face footprint determine the turn. At
  each turn three quadrants meet one, and the shared corner moves toward the lone quadrant by a
  quarter tile per axis. Where one rising face meets a level rim, the slope already rounds the
  turn in one direction, so the mesh bends only along the rim. The falloff, `(1 - d)²` within a
  tile, bends all adjoining patches and vertical closures together. With it one corner is round
  and a staircase of corners is a straight diagonal. Openings, raised structures and separate sea
  formations pin the outline.
- ground beside water draws back only where something is drawn under it. The water carries on
  under every tile that touches it at its level or above (`TerrainTile::water`), unless the ground
  falls away on another side, where it would run out. Water is drawn in whole tiles, so ground
  can't bend the edge of water that lies above it. On a level beach the water draws the coast
  itself, and rock draws back only over the sand in its artwork.
- land that ends in a cut bank stands at the tile's edge (`at_cut_bank`), and so does the rock behind
  it: the bank is drawn over the water from there, so neither sinks nor draws back.
- the coast at a cliff is the edge of the mesh there, as bent (`TerrainTile::sheer`), so the foam
  and the depth follow it.
- a wall that falls away to a side can end at a lip (`wall_ends_at_lip`). As in the artwork, the lip
  is drawn straight on under the wall, with a square corner: the wall keeps its profile down to it
  instead of rising to the lip's level, and its relief settles over its last tile.
- a corner between two lips faces away from the view (`terrain_far_corner.hpp`). As in the
  artwork, the ground on top reaches round into its tile: the rim is a quarter circle from one lip
  to the other, with the lips' rock along it, and the face falls away beyond. It is the same over
  sand, grass and water, and a staircase of such corners keeps a notch between each two.
- a wall beside lower ground or water has its edge bevelled by the drop that shows. Beside water
  that comes down from higher water (a waterfall) that is the drop to the falling water, so the
  rock along a fall keeps its edge. The bevel fades out next to a floor as high as the wall, so
  the crest meets the floor's lip without a notch.
- level rock beside water meets it with a wet foot. A shelf of level rock that ends at a drop
  drains and stays dry as far as it goes, up to the foot of a wall. So the rock beside a pool
  that ends in a waterfall is dry.
- a land boulder uses the height of the level floors along its sides when
  those floors agree. Otherwise it keeps the solved height. Only the mesh
  uses this adjustment. Collision and the player's elevation stay unchanged.
- consecutive south-facing drops in a rock wall share a downhill slope at
  each internal row. The smaller of the two drops sets that slope, so the wall
  stays continuous above a cave arch. A real landing ends the run. East and
  west faces keep their individual ledges. The faces of a layered cliff each
  end level, because its bands start again on every tile, and a waterfall
  keeps its own profile.
- coastal faces use the same corner heights, slope profile and relief as
  inland faces. Where four coastal tiles meet at the foot elevation,
  the nearest raised crest continues through enclosed intersections of
  the same rock style and water level. A gap in the rock stops the ridge.
  Where four rock corners over water enclose a summit, it rises one tier
  above the waterline. A submerged corner stores the water surface height and
  a separate flag. Only the foot sinks below that plane after shaping,
  so the seabed depth cannot steepen the exposed wall. The exporter
  joins blocked faces, lips, corners and rock tops where their height roles connect. A lip
  that shows ground of its own (a lawn above a lake) is that ground, not part of the rock.
  It samples open water and shallows on the outward sides. Blocked water
  contributes where its facing edge explicitly depicts a beach.
  When the samples agree on a water level,
  `coastal_rows` stores `1 + 2 * level + wet` in local half-steps (zero means no
  coastal layer). The wet bit marks rock over water, with a traced waterline.
  The facing edge of each water metatile determines the material at the dry foot.
  The `sand_edges` table in `grounds_bpee.json` lists the sides that show a strip of
  sand in the artwork. Only the matching quarters of the cliff carry sand. The
  shoreline spreads those quarters into the water and leaves the other sides exposed.
  A coast's cliff that looks out over sand on land at its own level, with no water by it,
  isn't part of the coast: that sand carries on to its foot. Nor is a boulder (four outer
  corners) with open ground at its own level beside it and ground or beach along at least half
  its foot. The shoreline counts all its tiles as that ground, so the beach's edge curves round it.
  The beach plane extends under the bent wall to cover the exposed strip.
  Where a sandy quarter or a raised lip touches water at the bank level,
  its outer corner meets that plane. An adjoining wet bank follows the
  slope of the raised tile at the join. Where two submerged faces meet,
  the shoulder extends into the diagonal water tile even when one face
  carries water in its own artwork.
  Bare stone at the foot also meets water under an adjacent offshore rock.
  The contour uses that water level in place of the offshore summit. At a
  level foot the wet footprint determines the turn. Only direct contact
  extends water under a bare face, so it cannot spread along a dry beach.
  This keeps Island Cave's narrow beach and draws stone down to the sea in Rustboro.
- the export marks sea rock in `rock_rows` with flag 16 and edges between
  distinct formations with north/east/south/west flags 1/2/4/8. A cliff's corner that the game
  left open, though all four tiles beside it are blocked (`patterns.walled_in`, mostly Route 126),
  is rock like them, here and in the view. The paired
  `rock_water_rows` give the water plane in each map's local half-steps. The
  exporter samples the solved shoreline along each connected mass, translates
  the samples through the connection shifts, and uses the most common elevation
  if they disagree. Each slice receives that plane in its own coordinates,
  even if it has no local water. The bridge applies connection shifts to both
  surface and water elevations.
  The view pins walkable landings to their solved elevation. A blocked
  interior shelf flattens the crown before the mesh tapers toward the
  waterline in both axes. This lets a shelf roll down into a diagonal
  inlet even when all four of its sides touch rock. Broad
  variations in world space shift the crest between tiers. Exposed shelves
  taper across a full tile with the underwater drop confined to the foot. A closed
  two-by-two outcrop uses an inclined cap, unequal shoulders and sloping flanks
  cut to the original footprint. World coordinates seed its shape and height. Ordinary outcrops, land boulders and cliff faces
  share one palette, grain and lighting calculation. Ground coverage blends
  the foot into the supporting floor. Water meets the same stone at the
  waterline. The same water material
  runs under the exposed edges and between adjacent formations. Other blocked
  terrain next to water retains its normal profile.
- the slope is then roughened by the style's shape, pushed sideways along the downhill
  direction so the cliff tops and feet stay where the heights put them;
- where two tiles don't blend (level ground beside a slope, water, another style)
  the higher rim is rounded off and a wall closes the drop.

Before meshing, `TerrainSurfaces` identifies mapped faces, rising slopes
and coastal banks. At a drop with no face tile, the higher floor owns the
exposed rim. Each rim inherits the nearest connected wall palette by walking
along the rim at the same elevation. Without a connected wall it uses its own
terrain style. This also supplies the hidden side of a lip. The rock fades
into the shelf between 0.06 and 0.42 tile from the edge, including the ends
of adjoining segments.

Dry faces and wet banks share one rock material. Ground blends into the face
between 0.04 and 0.38 tile from the nearest adjoining floor, with vertical
separation counting twice. An intermediate row of wall has no floor to sample,
even where a facet points upward. The ground a boulder stands on is a floor too. Stone floors carry their grain across the
join. The shader receives rock coverage in UV2.x and a wall marker of −2 in
UV.y. Normals control light and facets. Layered cliffs follow the same outline,
floor blend and colours; only their ribs and bands differ, and their UV.y holds
the number of bands. Waterfalls and isolated sea rocks retain their own profiles.

Ground colours blend between quarter centres. A tile whose ground changes is
drawn in smaller quads so the blend shows. The class colours are plain stand-ins until
the classes get real looks. Models that stand in the ground draw their ground surfaces
the same way (the ledges' grass: `WorldTerrain::grounds`), with
`assets/terrain/ground.gdshader`: it reads the same colours from a texture of one texel
per quarter tile and shares the terrain's mottle (`ground.gdshaderinc`). `godot/assets/terrain/terrain.gdshader` adds
broad facets to stone on land and at sea. Where all four quarters have the
`stone` look, a continuous grain in world coordinates crosses walkable ground,
blocked tiles and boulders.

The client requests ten subdivisions along shaped tiles. Creased and jagged
walls follow leaning columns in connected coordinates (`terrain_fracture.hpp`).
The difference between the two closest squared distances controls how deeply
a joint cuts the wall. The shader blends three projections of stone grain
according to the surface normal, keeping the detail continuous over a lip.

Before splitting the mesh into draw chunks, `TerrainHorizon` records the
highest shaped vertex in each fifth of a tile. Eight directions around each
vertex estimate how much nearby terrain blocks the sky above the tangent
plane. The mesh stores this value in CUSTOM1.x, independently of cave darkness.

Each layered cliff tile has
three horizontal dark bands between four light ones. The mesh supplies the
height within that face and pushes ribs outward across the bands. On straight walls,
flat fronts meet flat recesses through angled sides with sharp edges. Most ribs
span the face. Some widen on one side partway up, sharing one flat front with
the shorter section. Some widen gradually along one diagonal edge while the
opposite edge stays vertical. Others start or end within the face. Rib positions
and lengths follow world coordinates so they stay fixed across map changes.
The ribs turn with the slope around corners. Volcanic ridges
take their shadows from the mesh's own grooves. Ash hills soften the same facets.
Waterfalls keep their animated streaks.

Still to do: Route 118's lawn is solved level with the beach below its ledge, with only a rim of it half
a step up, and Route 114's
ash hills and other tilesets without roles come out flat.

## Sources

- **pret's decomp** (`decomp.py`): layouts, the maps using them and each tileset's
  metatile attributes, read from a pokeemerald checkout. Tilesets are named by symbol.
  Good for working on roles without a ROM.
- **A ROM** (`tools/mapviewer/rom.py`): the same maps read from the ROM by the bridge's
  own `GridReader`, through `gba3d-data` (`native/tools`, built by `make data-tool`;
  `tools/mapviewer/bridge.py` runs it). Ground classes are filled in by the bridge's
  `fill_ground` the same way, so the 3D view and the tools can't disagree. Tilesets are
  named by the `tilesets` section of `native/data/bpee.json` (every `gTileset_*`, written
  by `tools/gen_emerald_data.py`); a tileset it doesn't name is keyed by address
  (`0x0833ABCD`).

Ledge tiles carry the collision bit in the map data (Route 114), so `classify` checks
the jump behaviors before collision.

## In the map viewer

`make maps` runs the solver for every map (when scipy is installed; `--no-heights` skips
it). Each map page then has:

- a **Tile types** mode: every metatile on the map, grouped by the role it got and where
  the role came from (tile or map override, tileset table, behavior default, or the
  walkable/surfable/blocked fallback). A metatile with more than one role on the map has a
  dashed border. Clicking one shows it on the map. With the sidebar's hover toggle on,
  hovering one shows a tile that got that role from that source, with the 24 tiles around it.
- a **Classify** mode, the quick way to give a map's metatiles roles. It goes through
  the categories one at a time (flat, unknown, south face, door, side face, inner
  corner, outer corner, lip): click every metatile that is one. Flat writes `flat` (level with its
  neighbours), unknown writes `""` (the solver infers it); blocked metatiles are unknown
  and walkable ones flat without an entry, so these two are for the exceptions, or to
  record that a metatile was looked at. Metatiles taken by an earlier category drop out of
  the later ones. Then it goes through the directions of the categories that have them
  (a side face looks east or west, a corner points north-east, …): click every one that
  has that direction; on a category's last direction, the ones left start picked. The
  pool is the map's blocked metatiles, plus those with a door behaviour (walkable ones on
  request; ledges are left out, their behaviour sets them), and metatiles that already have a role start picked, so a
  pass is also a review. A summary lists the changes; "Add to role changes" puts them
  with the Tile types picks below, for the whole tileset or this map only. Progress is
  kept per map in the browser.

  It can also classify a **whole tileset**: the map's primary or secondary one, every
  metatile it has, not only those this map uses. Those used here come first, then those
  other maps of the site use (the 5x5 hover preview shows them on one of those maps),
  then those no map of the site uses. Blocked means blocked on some map of the site.
  Picks go to the tileset, and progress is kept per tileset, so any map using it can
  carry on. (`maps.js` has, for each map and each metatile it uses, one sample place and
  whether it's blocked there.)

  "Hide metatiles that already have a role" leaves out those with an entry in the table
  (an unknown `""` included) or a change not downloaded yet, so a pass covers only the
  new ones; their roles stay as they are. The choice is kept in the browser.
- **role editing** in the Tile types mode: each metatile has a role picker, and the bar
  above the list chooses whether a pick goes to the whole tileset (`tilesets`) or to this
  map only (`maps.<MAP>.metatiles`). Picks are kept in the browser, shared by every page
  of the site, and listed in the bar, where each can be undone. "Download
  roles_bpee.json" gives the table with the picks merged in: put it in `tools/heights/`
  and rebuild (`make maps`) to see the heights. Picks the rebuilt table already has drop
  off the list. "default" removes an entry; "unknown" writes `""`.
- a **Height role** layer: tiles coloured by role, with its name (`?` for unknown).
- a **Height** layer: the solved heights in half-steps, coloured low (blue) to high (red),
  and every bent constraint as a bar on the edge it bends (red: hard, yellow: a
  preference, cyan: a hidden cliff between unknowns). The sidebar lists them; clicking one
  zooms to it.
- the role, its source and the height under the cursor.

## Next

1. Fill in the cliff roles of `gTileset_General` and the secondary tilesets, a route at
   a time, until the bends left are real contradictions.
2. Close the loops of maps whose heights don't add up, by fixing roles where a seam
   bends, or by solving the overworld as one program with a faster solver (min-cost
   flow).
