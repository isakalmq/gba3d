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

`tools/heights/roles_bpee.json`, written by hand. Lookup, most specific first:

1. `maps.<MAP>.tiles["x,y"]`: one tile on one map.
2. `maps.<MAP>.metatiles["0x17A"]`: a metatile on one map (for metatiles that mean
   different things on different maps).
3. `rocks`: a rock standing in the sea or in shallow water, whatever its size
   (`tools/heights/patterns.py`, `rocks()`). Rock pieces joined side by side make one piece
   of rock; it stands in the sea if water lies beside it on every side. Corner to corner it
   may touch other rock: pieces in the sea that touch make one rock, and a rock whose tip
   just touches the corner of a cliff on the shore (Route 105) is still a rock in the sea.
   Its edge is raised a step above the water and each ring further in a step more, up to
   `rise` steps (default 1): each tile is a lip on its sides that face lower ground (out of
   the rock or a ring further out), and flat if none do:

   ```json
   {"pieces": {"gTileset_General": "06B-06D 071 073-075 079 ... 172-176 17A-17E 182 184 1FA 1FB",
               "gTileset_Mossdeep": "202 203 33B-33E"},
    "water": {"gTileset_General": "150 151 152 153 158 159 ..."},
    "water_behaviors": ["MB_SHALLOW_WATER"], "rise": 3}
   ```

   `pieces` and `water` are hex metatile ids or ranges per tileset (Mossdeep's pointed rocks
   are its tops over the General tileset's bottoms; the pieces drawn over shallow water at a
   rock's foot are pieces too). Water is a tile whose behaviour is surfable, whatever its
   collision (the sea walled off at a map's edge), one with a behaviour in `water_behaviors`
   (shallow water), one of `water`'s metatiles (the grey rocks, which stand in the sea
   themselves) or past the map's edge. Rings count from the map's edge too, so a rock across
   a seam is a step high there on both maps and they meet level. This covers Emerald's brown
   rocks of one row, of four pieces, the round 3x3 boulders (Route 104), chains of them and
   the big outcrops of Routes 105 and 124 to 134, and Route 115's olive rocks (a second
   entry); the same pieces in an outcrop that touches land (a beach, an island's sand) keep
   their tileset roles. A rock takes over any pattern block it holds.
4. `patterns`: a block of metatiles found whole on a map, whose tiles take roles as one
   (`tools/heights/patterns.py`). Emerald's brown rocks of four corner pieces standing in the sea
   are the reason (the grey ones in rippling water are an object, `sea_rock`, in
   `docs/objects.md`): the same pieces also make the corners of bigger outcrops, where they
   are `corner_out_*`, but a rock of only those four has no middle to be high, so as a
   block each piece is a lip on its two outer sides and the rock stands a step up:

   ```json
   {"tileset": "gTileset_General", "rows": ["175 176", "17D 17E"],
    "roles": ["lip_n+lip_w lip_n+lip_e", "lip_s+lip_w lip_s+lip_e"]}
   ```

   `rows` go top first, cells separated by spaces; a cell is a hex metatile id or several
   joined by `|` (any of them). `roles` has the same shape (`?` is unknown). A block must lie
   whole inside the map.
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

Another joins **the ground around a pattern's block or a rock** (`pattern.level`): the tiles around
a rock, diagonals too, that make no claims (water, flat ground, unknown) are tied level.
Rocks in a row touch corner to corner and wall off pools of sea (Route 124); without it
each pool could float to a level of its own, and the maps around would bend to fit.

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
| `pattern.level` | 500 | the ground around a pattern's block (a rock in the sea) isn't all level |
| `lip.prefer` | 50 | a drop of unknown size is more than one step |
| `side.prefer` | 100 | a side face rises more than one step (a steeper hill) |
| `corner.steep` | 100 | a corner's high side is more than one step up |
| `ridge` | 100 | the two sides of a ridge (claims that each say the other side is up, or down) aren't level |
| hard | 10 000 | a contradiction: a face, a flat, a ledge's or lip's range |

Then each term's cost is multiplied by 4 for each of its two tiles the player can be on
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
file by hand. It takes about a minute.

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

**Terrain styles and colours.** The file also says how each tile's rock looks, so the 3D
view can draw mountains of different kinds. `tools/heights/styles_bpee.json` (edited by
hand) names the styles and gives each a shape and a few numbers:

| shape | looks like | Emerald |
|---|---|---|
| `creased` | rock with crevices running down it | the general mountains (Routes 111, 112, 120, ...) |
| `strata` | horizontal bands, a groove at the foot of each | Fallarbor's and Route 114's layered cliffs |
| `rounded` | soft lumps | the ash-covered hills around Route 113 |
| `jagged` | sharp ridges and deep crevices | Lavaridge and Mt Chimney |
| `smooth` | streaks falling down it | waterfalls |

`steepness` is how sharply a slope turns from its foot to its top, `relief` how far the
shape pushes the surface, `detail` how fine its crevices are and `bands` how many strata
a cliff has. `mound: true` is for rock that stands on its own (`boulder`, the brown rocks in
the sea, and `boulder_ash`, Route 115's olive ones): a round dome per rock of any size, its
foot below the water it stands in, pale (its lip colour) toward its top, instead of a block
with a wall round it
([below](#exported-heights)).
Which style a tile gets: the map's own overrides (a tile, then a metatile), then a rock in
the sea (`rocks`, as in the role table, with a `style`), then a pattern
(`patterns`, a block of metatiles found whole, as in the role table), then the tile's behaviour (`MB_WATERFALL`), then its tileset's metatile ranges, then the
tileset's default, then the table's default. A new kind of mountain is a new entry here;
a second game gets its own table.

Colours come from the game's graphics (`tilegfx.py` reads the decomp's tiles and
palettes): for each style, the pixels of its cliff metatiles (the `face_`, `side_`,
`corner_`, `lip_` and `door_` roles), grass and water left out, give its `crease` (the
darkest), `face` (the upper middle), `lip` (the brightest) and `top` (the commonest lip
colour); a pattern's style samples its block's metatiles (the first id of each cell), and
a rock's style that nothing else samples (`boulder_ash`) samples the rock's pieces.
`colors` in the table overrides any of them. Every tile also gets a ground
colour, its metatile's commonest pixel; blocked tiles without a cliff role (trees,
rocks) take the commonest colour of the walkable ground around them, so the terrain under
a forest reads as grass. A map stores its ground colours as a palette of up to 62 and a
digit per tile. `Heights::style_at` and `Heights::ground_at` look them up, across
connections as `at` does.

**Objects.** A blocked tile is rock, for the terrain to shape, unless an object stands on
it: a tree, a fence or a building, found by its metatiles (`native/data/objects_bpee.json`;
see [objects.md](objects.md)). The view finds objects in the map buffer itself, so the
heights file doesn't carry them.

**Ground classes.** What the ground is, per quarter tile (8x8 pixels): `grass`,
`grass.tall`, `grass.path` (the pale grass paths of routes and Oldale), `path` (the
pale paved paths of cities), `path.dirt`, `earth`, `sand`, `rock`, `ash`, the pavings
(`paving.cobble`, `paving.slab`, `paving.brick`, `paving.tile`), wood (`wood.deck`,
`wood.log`, `wood.bridge`), water and so on (`tools/heights/grounds_bpee.json`, which
lists them with a plain colour each). A dotted name belongs to a family (`paving`), for
a view without a look for the exact class. Most outdoor ground is `MB_NORMAL`, so the
game doesn't say: the table gives each metatile a class, or one per quarter
(`[nw, ne, sw, se]`) for the metatiles where two grounds meet, so a path's edge lies where
the game draws it. How a 3D view draws the meeting of two classes is up to the view.

- `python3 tools/heights/grounds.py seed ../pokeemerald` fills in the walkable metatiles
  of outdoor maps the table doesn't list: by behaviour where the game has a word for it
  (tall grass, sand, water, bridges), else each quarter as the class of the most alike
  quarter of the table's `examples` (which colours it has, and how much of each). Only
  what's drawn under people counts: both layers of a "covered" metatile, else the lower
  one (a tree's crown or a roof's eaves drawn over people aren't ground). A quarter too
  unlike every example stays unknown (`null`). Edit the guesses by hand; seeding keeps
  what's there.
- `covered` means something stands on the ground. Covered quarters, blocked tiles (trees,
  buildings, fences, rock), cliffs (tiles with a cliff role) and unknown quarters take
  the ground around them (`grounds.resolve`): in rings outward from the known quarters,
  each the commonest class among its neighbours. Water (`fill_last`) only fills what land
  can't reach, so a tree by a pond stands on the grass behind it.

The export writes each map's resolved classes in `ground_class_rows` (a digit per
quarter, twice the map's size each way) and the classes in `ground_classes`;
`Heights::ground_class_at` looks them up across connections, in quarter coordinates. Each
class says whether it fills last (`fill_last`, water) or is no ground at all (`unknown`:
`covered`, `none`), so the bridge's `fill_ground` can fill the same way past a map's edge,
where no map is connected and the game draws its border block (Littleroot's border forest):
the 3D view gives that the ground around it, the town's grass, with the trees on top. The
map viewer's **Ground class** layer shows them (faint: filled in), and hovering a tile
lists its four quarters'.

**In the 3D view.** `WorldView3D` uses the solved heights when the current map has them
(and its size matches the buffer's): a tile's ground stands half a unit per half-step,
so a cliff is one tile tall. People and the camera follow the ground, blended between
tiles while they move. Maps without heights still use the game's elevation and boxes.

The ground is one mesh, made on the fly by `emerald::build_terrain` (`native/src/terrain.hpp`,
no Godot in it) each time the view rebuilds the map:

- tiles people stand on (and signs, ledges, houses' plots) are level quads at their height;
  so are the tiles under an object ([objects.md](objects.md)); one without a model yet gets a
  white crate with a cross on each side, the size of its footprint;
- blocked tiles (rock, waterfalls) and what stands on free ground (trees) are *free*: each corner takes the highest tile
  meeting there, and the tile blends between its corners along its style's steepness, so
  a cliff face rises across the blocked tile below the higher ground, where the GBA draws
  its rock, and a mountain of many blocked tiles becomes one hill. A mound style's tiles
  (a boulder) are shaped on their own, one round dome per rock whatever its size: its peaks
  are the middles of its biggest squares of tiles (where four meet, a 3x3 rock's middle
  tile, each tile of a rock one row tall), peaks of a size side by side are joined into a
  ridge, and each falls away to the ground around it, reaching a little past its square so
  the outline is round and the foot lies under the water it stands in. A dome rises at
  most twice its reach, so small rocks are low, and is as high as its peak's tile (a big
  rock's middle, a few rings in, is higher). The view draws water over a mound's tiles
  when water is beside them (`water_under`); a mound doesn't lift the corners it shares
  with other free tiles, and the view makes all of a boulder's tiles rock, its walkable
  middle and its corners drawn with water's behaviour too;
- a rock's foot in the sea (`rock_foot`: bare rock, no higher than the water beside it, with
  no walkable ground among its neighbours, such as the bottom row of a cliff standing in the
  sea) is sunk to the water's bed and the water drawn over it, so the rock rises straight out
  of the water instead of from a ledge at the water's level; water meets the other tiles'
  corners with its bed;
- the slope is then roughened by the style's shape, pushed sideways along the downhill
  direction so the cliff tops and feet stay where the heights put them;
- where two tiles don't blend (level ground beside a free tile, water, another style)
  the higher rim is rounded off and a wall closes the drop.

Slopes are coloured with the style's face and crease colours, rims with its lip, and
level parts (of level tiles, and of free ones: under trees, on cliff tops) with the
ground class's colour, blended between quarters' centres; a tile whose ground changes is
drawn in smaller quads so the blend shows. The class colours are plain stand-ins until
the classes get real looks. Models that stand in the ground draw their ground surfaces
the same way (the ledges' grass: `GroundSurfaces` in `world_view_3d.cpp`), with
`assets/terrain/ground.gdshader`: it reads the same colours from a texture of one texel
per quarter tile and shares the terrain's mottle (`ground.gdshaderinc`). `godot/assets/terrain/terrain.gdshader` adds
each shape's fine detail per pixel (crevices, bands, blotches, falling streaks).

Still to do: ledge pieces still assume level ground on both sides, and Route 114's
ash hills and other tilesets without roles come out flat.

## Sources

- **pret's decomp** (`decomp.py`): layouts, the maps using them and each tileset's
  metatile attributes, read from a pokeemerald checkout. Tilesets are named by symbol.
  Good for working on roles without a ROM.
- **A ROM** (`tools/mapviewer/rom.py`): the same maps read from the ROM. Tilesets are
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

## First results

`tilesets.gTileset_Fallarbor` has the five cliff metatiles of Route 114's north end
(0x268-0x26A south face rows, 0x270 and 0x278 side faces). With them and the behavior
defaults, the terraces, the waterfall (three rows, three steps) and the lake above it
come out right. The bends that are left point at:

- **Double-width side faces.** West of the upper lake the side face is two columns of
  0x270, which is two steps (see the decisions above), but the south faces around it
  allow one. Some of those tiles still need other roles (corners, most likely).
- **Diagonal staircases** with metatiles that have no role yet (0x303, 0x314, 0x31C,
  0x2ED…).

## Next

1. Fill in the cliff roles of `gTileset_General` and the secondary tilesets, a route at
   a time, until the bends left are real contradictions.
2. Model the drops: cliff faces, side faces and corners from their metatiles instead
   of plain boxes, and ledge pieces that drop half a step (or a full one).
3. Close the loops of maps whose heights don't add up, by fixing roles where a seam
   bends, or by solving the overworld as one program with a faster solver (min-cost
   flow).
