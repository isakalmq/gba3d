# Overworld models

Outdoor models for the 3D layer, built from code in Blender like the interior pieces: the
props that stand all over Hoenn's towns and routes, and Littleroot's lab. They share
`../interior/kit.py` and `../interior/preview.py`, and follow the style, conventions and
colour rules in `../interior/README.md`. The Littleroot house (`../littleroot_house.py`)
is the older model they stand beside: flat colours from the GBA palette and real roof
tiles as geometry.

```
tree.py       the General tileset's round tree               -> godot/assets/overworld/tree.glb
evergreen.py  one-tile evergreen along route paths           -> godot/assets/overworld/evergreen.glb
flowers.py    a flower bed tile (metatile 0x004)             -> godot/assets/overworld/flowers.glb
planter.py    two planted troughs (General 0x007)            -> godot/assets/overworld/planter.glb
flower_box.py Verdanturf's boxes of roses, one tile and two tiles deep (both, or --variant NAME)
                                                             -> godot/assets/overworld/flower_box.glb, flower_box_long.glb
tall_flowers.py  two blossoms on stems, yellow and blue or pink and white (both, or --variant NAME)
                                                             -> godot/assets/overworld/tall_flowers_yellow.glb, tall_flowers_pink.glb
hedge.py      Petalburg’s clipped garden hedge              -> godot/assets/overworld/hedge.glb
fence.py      Verdanturf’s white fence, six joining pieces    -> godot/assets/overworld/fence.glb
iron_fence.py Rustboro’s wrought iron railing and Lilycove’s blue one, the same six
                                                             -> godot/assets/overworld/iron_fence.glb, blue_fence.glb
log_fence.py  Mauville’s fence of short logs, the same six    -> godot/assets/overworld/log_fence.glb
sign.py       the metal signboard (metatile 0x003)           -> godot/assets/overworld/sign.glb
wood_sign.py  the wooden board of the trainer tips (0x01b)   -> godot/assets/overworld/wood_sign.glb
tall_grass.py  tall grass, long grass and grass under ash, a tile's worth each
                                                             -> godot/assets/overworld/tall_grass.glb
ground_patches.py  puddles and beds of soft soil, nine tiles each (a bed also with lower rows and full corners)
                                                             -> godot/assets/overworld/puddle.glb, soil_bed.glb
sea_rock.py   the grey rock in the sea, a 2x2 block (0x150 0x151 / 0x158 0x159 and its variants)
                                                             -> godot/assets/overworld/sea_rock.glb
gym.py        town gym and sign (--variant gym|gym_sign)    -> godot/assets/overworld/gym.glb, gym_sign.glb
birch_lab.py  Professor Birch's lab, Littleroot's 7x5 block  -> godot/assets/littleroot/birch_lab.glb
poke_building.py  the Pokémon Center and the Poké Mart, every town's 4x4 blocks (--variant pokemon_center|poke_mart)
                                                             -> godot/assets/overworld/pokemon_center.glb, poke_mart.glb
oldale_house.py   Oldale Town's house, a 4x4 block            -> godot/assets/overworld/oldale_house.glb
petalburg_house.py both sizes of Petalburg house (--variant petalburg_house|petalburg_house_wide)
                                                             -> godot/assets/overworld/petalburg_house.glb, petalburg_house_wide.glb
route104_building.py  the Pretty Petal flower shop and Mr. Briney's cottage (both, or --variant NAME)
                                                             -> godot/assets/overworld/flower_shop.glb, briney_cottage.glb
verdanturf_house.py  both sizes of Verdanturf's log house (both, or --variant NAME)
                                                             -> godot/assets/overworld/verdanturf_house.glb, verdanturf_house_wide.glb
battle_tent.py  the Battle Tent of Verdanturf, Slateport and Fallarbor, a 5x5 block
                                                             -> godot/assets/overworld/battle_tent.glb
rustboro_building.py  Rustboro's seven brick buildings and Devon's headquarters (all, or --variant NAME)
rustboro_fountain.py  Rustboro's fountain: a stone pool, a bowl, and water the game animates
                                                             -> godot/assets/overworld/rustboro_*.glb, devon.glb
cave_entrance.py  loose stones at cave entrances       -> godot/assets/overworld/cave_entrance.glb
ledges.py     the ledge kit: one mesh per LedgeShape, and steps -> godot/assets/overworld/ledges.glb
stairs.py     a tile of the stone stairs cut into cliffs (0x0AF, 0x0CF) -> godot/assets/overworld/stairs.glb
bridge.py     a wooden bridge or dock over water: a tile of planks for each set of open edges, with and without posts, and ripples
                                                             -> godot/assets/overworld/bridge.glb
log_bridge.py  the log bridge people also pass under (Routes 119, 120; also over Route 114's lake): a tile of logs for each set of open edges
                                                             -> godot/assets/overworld/log_bridge.glb
cycling_road.py  Route 110's raised Cycling Road: a tile of deck for each set of open edges, its ramps and pillars
                                                             -> godot/assets/overworld/cycling_road.glb
fortree.py    Fortree's tree houses with their platforms and ladders, and its giant trees (both, or --variant NAME)
                                                             -> godot/assets/overworld/treehouse.glb, fortree_tree.glb
rope_bridge.py  the rope bridge between them: a tile of slats for each set of ends, and the same lowered under a person
                                                             -> godot/assets/overworld/rope_bridge.glb
fallarbor_house.py  Fallarbor's plank house, plain, with Cozmo's telescope and under Route 113's ash (all, or --variant NAME)
                                                             -> godot/assets/overworld/fallarbor_house.glb, fallarbor_house_telescope.glb, fallarbor_house_ash.glb
fallarbor_tree.py   the clipped tree of Fallarbor and Routes 113 and 114
                                                             -> godot/assets/overworld/fallarbor_tree.glb
fallarbor_ground.py  the sprouts, grey-green rocks, heaps of ash and small crater on the soil there (all, or --variant NAME)
                                                             -> godot/assets/overworld/sprout.glb, olive_stone.glb, pale_stone.glb,
                                                                ash_heap.glb, crater.glb
mossdeep_house.py  both sizes of Mossdeep's house (both, or --variant NAME)
                                                             -> godot/assets/overworld/mossdeep_house.glb, mossdeep_house_wide.glb
space_center.py  Mossdeep's Space Center, with the rocket on its pad behind it
                                                             -> godot/assets/overworld/space_center.glb
mossdeep_nature.py  Mossdeep's clipped trees, small and big, and its white rock (all, or --variant NAME)
                                                             -> godot/assets/overworld/mossdeep_tree.glb, mossdeep_tree_big.glb, white_rock.glb
slateport_house.py  Slateport's house, small and wide, and the Seashore House on Route 109 (all, or --variant NAME)
                                                             -> godot/assets/overworld/slateport_house.glb, slateport_house_wide.glb, seashore_house.glb
slateport_harbor.py, slateport_museum.py, slateport_shipyard.py, slateport_fan_club.py, slateport_lighthouse.py
              Slateport's big buildings, one each          -> godot/assets/overworld/<script's name>.glb
market.py     the market's stalls and gate, and its goods (both, or --variant NAME)
                                                             -> godot/assets/overworld/market_stall.glb, market_goods.glb
abandoned_ship.py  Route 108's Abandoned Ship and the ramp up to it
                                                             -> godot/assets/overworld/abandoned_ship.glb
beach.py      Route 109's parasols, sun loungers and air mats (all three, or --variant NAME)
                                                             -> godot/assets/overworld/parasol.glb, sun_lounger.glb, air_mat.glb
boats.py      the sailing boats and the rowing boat on its trestles (both, or --variant NAME)
                                                             -> godot/assets/overworld/sailboat.glb, rowboat.glb
quay.py       the low white wall along quays and causeways, the bollard and the round bush (all, or --variant NAME)
                                                             -> godot/assets/overworld/sea_wall.glb, bollard.glb, round_bush.glb
dewford_house.py  Dewford's house and its Town Hall, a tile wider (both, or --variant NAME)
                                                             -> godot/assets/overworld/dewford_house.glb, dewford_hall.glb
dewford_nature.py  Dewford's slim tree, and the brown rock of beaches and the desert (both, or --variant NAME)
                                                             -> godot/assets/overworld/dewford_tree.glb, brown_rock.glb
lilycove_house.py  Lilycove's house, and the Trainer Fan Club, a tile wider (both, or --variant NAME)
                                                             -> godot/assets/overworld/lilycove_house.glb, lilycove_house_wide.glb
lilycove_museum.py  the Lilycove Museum and the flight of steps up to it (both, or --variant NAME)
                                                             -> godot/assets/overworld/lilycove_museum.glb, lilycove_museum_steps.glb
lilycove_store.py, lilycove_contest_hall.py, lilycove_motel.py, lilycove_harbor.py
              Lilycove's other big buildings, one each     -> godot/assets/overworld/<script's name>.glb
beacon.py     the white beacon on Lilycove's cape          -> godot/assets/overworld/beacon.glb
pacifidlog_house.py  Pacifidlog's hut under its thatched roof -> godot/assets/overworld/pacifidlog_house.glb
raft.py       Pacifidlog's rafts of reed, a mesh per set of edges, and the steps down to the logs
                                                             -> godot/assets/overworld/raft.glb
floating_logs.py  one of Pacifidlog's floating logs, in the parts the game moves
                                                             -> godot/assets/overworld/floating_logs.glb
mauville_house.py  Mauville's houses, the cycle shop and the flat-roofed block, and in the same style the Trick
              House, the Cycling Road's gate houses and the Winstrates' house (all, or --variant NAME)
                                                             -> godot/assets/overworld/mauville_house.glb, _house_shut, _house_iron, _bike_shop, _block, trick_house.glb, cycling_road_gate.glb, winstrate_house.glb
mauville_game_corner.py  Mauville's Game Corner            -> godot/assets/overworld/mauville_game_corner.glb
parked_bikes.py  two of the bicycles outside the cycle shop -> godot/assets/overworld/parked_bikes.glb
hot_spring.py  Lavaridge's hot spring in its ring of rocks, the duckboards and steps to it, the heaps of hot sand
              and the steam (all, or --variant NAME)
                                                             -> godot/assets/overworld/hot_spring.glb, duckboard.glb, sand_heap.glb, steam.glb
battle_tower.py, battle_dome.py, battle_factory.py, battle_pyramid.py, battle_palace.py, battle_arena.py, battle_pike.py
              the Battle Frontier's seven facilities, one each (battle_arena.py also the gate before it, or --variant NAME)
                                                             -> godot/assets/overworld/<script's name>.glb, battle_arena_gate.glb
frontier_building.py  the Battle Frontier's houses, lounges, Exchange Service Corner, Ranking Hall and reception gate
              (all, or --variant NAME)                     -> godot/assets/overworld/frontier_house.glb, frontier_house_wide.glb, frontier_lounge.glb, exchange_corner.glb, ranking_hall.glb, reception_gate.glb
frontier_props.py  the arches over the Battle Frontier's road, the flags on its walls and its troughs of flowers
              (all, or --variant NAME)                     -> godot/assets/overworld/frontier_arch.glb, frontier_flag.glb, flower_trough.glb
pokemon_league.py  the Pokémon League with its porch and sliding door -> godot/assets/overworld/pokemon_league.glb
league_gate.py  the two gates on the way to the League, wide and narrow -> godot/assets/overworld/league_gate.glb
cobble_wall.py  Ever Grande's low stone wall, a mesh per way it joins its neighbours -> godot/assets/overworld/cobble_wall.glb
low_flowers.py  Ever Grande's low flowers, two plants to a tile (all, or --variant NAME)
                                                             -> godot/assets/overworld/low_flowers_pink.glb, low_flowers_yellow.glb
waterfall.py  the waterfalls of the General tileset, a tile at a time -> godot/assets/overworld/waterfall.glb
weather_institute.py  Route 119's Weather Institute: a hall between two round towers of glass with domes on top
                                                             -> godot/assets/overworld/weather_institute.glb
trainer_hill.py  Route 111's Trainer Hill: the hall behind the rocks and the gate in the cliff
                                                             -> godot/assets/overworld/trainer_hill.glb, trainer_hill_gate.glb
mirage_tower.py  Mirage Tower in the desert                  -> godot/assets/overworld/mirage_tower.glb
safari_entrance.py  the Safari Zone's entrance on Route 121 -> godot/assets/overworld/safari_entrance.glb
field_things.py  the rock to smash, the fossil, Birch's bag and the item ball, which the game draws as sprites
                                                             -> godot/assets/overworld/breakable_rock.glb, fossil.glb, birch_bag.glb, item_ball.glb
kecleon.py    Kecleon, a sprite too                          -> godot/assets/overworld/kecleon.glb
route_pokemon.py  Pikachu, Azumarill, Zigzagoon and Poochyena, sprites too
                                                             -> godot/assets/overworld/pikachu.glb, azumarill.glb, zigzagoon.glb, zigzagoon_olive.glb, poochyena.glb
                (they and Kecleon are balls melted into one skin, ../interior/skin.py)
briney_boat.py  Mr. Briney's boat, a sprite too              -> godot/assets/overworld/briney_boat.glb
cut_tree.py  the small tree of round balls that Cut fells, a sprite too -> godot/assets/overworld/cut_tree.glb
berry_trees.py  the thirty plants berries grow on, each in three stages, and the two all share (`--only KIND,...`)
                                                             -> godot/assets/overworld/berry_<kind>.glb, berry_early.glb
                (made of the leaves, balls, stems and flowers in ../interior/plants.py)
cable_car.py  the cable car's station (Route 112, Mt. Chimney), its pylons and the cable -> godot/assets/overworld/cable_car_station.glb, cable_car.glb
rock_stairs.py  a tile of the worn steps in brown rock (0x0E8) -> godot/assets/overworld/rock_stairs.glb
secret_base.py  the big pointed tree and the long shrub that Secret Power opens into a secret base
              (all, or --variant NAME)                       -> godot/assets/overworld/secret_tree.glb, secret_shrub.glb
acro_rail.py  the white rail for the Acro Bike, a tile of it each way -> godot/assets/overworld/acro_rail.glb
sootopolis_building.py  Sootopolis's houses and tower houses, each with a door, a pointed window or a diamond
              window (all, or --variant NAME)                -> godot/assets/overworld/sootopolis_house.glb, sootopolis_tower.glb, each also _shutters and _diamond
sootopolis_stone.py  Sootopolis's low walls, its steps, the Cave of Origin's gate and the posts before it
                                                             -> godot/assets/overworld/sootopolis_wall.glb, _steps.glb, _gate.glb, _post.glb
lamppost.py   Rustboro's street lamp (0x212 or 0x213 over 0x21a)       -> godot/assets/overworld/lamppost.glb
bike.py       the player's bike (frame, two wheels, saddle and grips marks)
                                                             -> godot/assets/overworld/bike.glb
surf_pokemon.py  the Pokémon the player surfs on (body, marks for the saddle, hands and feet)
                                                             -> godot/assets/overworld/surf_pokemon.glb
fly_bird.py   the bird the player flies on (body, two wings, a saddle mark)
                                                             -> godot/assets/overworld/fly_bird.glb
ledges_preview.py  lays the ledge kit out like WorldView3D does and renders it for review
```

```bash
blender -b --factory-startup -P tools/blender/overworld/sign.py          # -> godot/assets/overworld/sign.glb
blender -b --factory-startup -P tools/blender/interior/preview.py -- godot/assets/overworld/sign.glb /tmp/sign \
    --outdoor --grid 0,0 --ref crop.png [--no-player] [--views game,hero,front,top,side]
make godot GODOT=godot                                                   # import into the project
```

`--outdoor` renders on grass tiles in the GBA's grass colour (#73c6a5), lit by a sun from
WorldView3D's direction and a sky, so an unshaded horizontal surface comes out at about its
sRGB colour. `--grid X,Y` lines the tiles up with the piece's own: `0,0` for a one-tile
piece, `0,0.5` for the lab, `0.5,-0.15` for a tree.

## Architectural style

Follow the [building workflow](../../../.claude/skills/model-building/SKILL.md) for placement, export and review.

Aim for a soft, colourful town where houses, shops and landmarks look built to the
same scale. Keep each building's distinctive silhouette and colours from the original
map. Judge detail by how it reads from the game camera. Use the building budget
below for new work. Petalburg’s two house sizes share the same door and window
proportions, board spacing and roof pitch. The wider house adds a window and two
columns of shingles per slope.

- **Edges.** Round exposed corners so they catch a narrow highlight. Use similar
  bevel widths on matching trim across buildings. Start with a bevel of 0.012
  tile for small trim. Use one segment for repeated roof details. Give larger forms softer edges.
- **Roofs.** Give eaves a visible thickness and keep it consistent across similar
  roofs. Use broad, evenly spaced shingle courses on tiled houses. Check the side
  view for gaps and ridge caps hanging below the tiles. Keep smooth landmark roofs
  recognisable with a rounded lip and a few clear seams.
- **Openings.** Align the doorway with the map's entrance tile. For a small house,
  start with a door roughly one tile wide and two high. Compare sill heights,
  window proportions and frame widths with neighbouring houses. Set doors and
  windows back into the wall, about 0.1 tile (`kit.carve`, `kit.cut`).
- **Palette.** Reuse warm wall and wood tones, cool blue glass and muted slate
  trim. Reserve stronger colours for roofs, doors and signs. Preserve the red
  Center and blue Mart roofs so players can identify them at a glance.
- **Materials.** Glass, wood, bare metal and painted metal are shared by every model: the
  script picks the colour and `kit.glass`, `kit.wood`, `kit.metal` or `kit.painted_metal`
  says what it is ([shared finishes](#shared-finishes)). Don't model or paint the reflections the
  sprite draws on glass (streaks, a paler band, panes of two blues), or grain on a board.
- **Overhangs.** Let the roof cast a soft shadow onto the upper wall. Check that
  doors and signs remain legible in shade. Avoid painting a dark stripe into
  the wall material, which would double the shadow under directional light.
- **Surfaces.** Start with solid, mostly matte colours. Keep any texture broad
  and low contrast. Remove grain, wear and tiny seams that shimmer or compete
  with characters at gameplay zoom.

Review the front and side with the player visible in the outdoor preview above.
Then check the building beside its neighbours in Godot at the same zoom and
lighting. Simplify details that disappear at that distance and spend geometry
on the silhouette, entrances and roof edges first.

### Shared finishes

`kit.glass("#6fb6ee")` is a material of its own, and `kit.stone(name, top, side)` is what `kit.rock` makes
loose rocks of, in the colours of the sprite's lit top and dark sides. The other three mark a colour of a
`kit.Palette`, which keeps them in one material per finish:

    COLOURS = {"wall": "#cad8ee", "log": kit.wood("#f4e19a"), "rail": kit.painted_metal("#4e5878")}
    p = kit.Parts(kit.Palette(NAME, COLOURS), glass=kit.glass("#6db4f0"))

The glb holds only the colours, in materials named `set_glass`, `set_wood`, `set_metal`,
`set_painted_metal` and `set_stone`. The client draws those with their own shaders
(`godot/assets/lighting/paint_<finish>.gdshader`, the looks in `finishes.gdshaderinc`): grain in
wood, a sheen on what is round in metal, and on stone a rough, matte grain in the cliffs' colours: a pale
top that breaks off raggedly into dark sides, pits and grit, from the world position, so no two rocks look
the same. Glass is its plain colour with a reflection of a bright sky
on it (`glass.gdshaderinc`), soft slanting patches that slide over the pane as the camera moves.
Glass and screens in rooms use it too. To change how glass looks, change its shader, and every
window follows with nothing exported again. Blender's own previews show the plain colours. Each
finish a model uses is one more draw surface.

The grain runs along each loose piece's longest edge (`lay_grain` in `interior/finish.py`), so
model boards as separate pieces. A new finish needs a line in `finish.py`'s table, a shader and
a line in `SharedFinishes` (`client/src/world_lighting.cpp`); `test_finishes.py` checks that they
agree.

### Doors

A door the game animates is a separate object in the building's GLB, so WorldView3D can open
it. Its name says how: `door_swing_right` or `door_swing_left` (hinged on that side as seen
from the front, opening inwards about its origin), `door_slide_right` or `door_slide_left`
(sliding its own width that way), `door_narrow_right` or `door_narrow_left` (narrowing towards
its origin on that side, which looks the same as sliding for a pane with only level bands on
it, where the wall is too short to slide into: the gym), `door_slide_up` (sliding its own height
up, the Battle Factory's shutter). `kit.door_leaf` makes one from its
parts. Follow the sprite's frames in the decomp's `graphics/door_anims`: Hoenn's houses hinge
on the right, the Center's and Mart's pane slides right, a gym's two panes part.

- Behind the door goes a dark doorway about a tile deep (material `inside`), since the player
  walks to the middle of the door's tile before the game hides them. `kit.cut` cuts it out of
  the building's solids.
- Set the door back in its doorway, never in front of the wall. A sliding pane moves into the
  wall behind its face, so nothing else is needed to hide it, unless it passes a window: set it
  further back than the glass.
- The door's middle must be over the map's door tile: that is how the view knows it.
- Set `meshes/generate_lods=false` in the model's `.glb.import`. With Godot's simplified meshes,
  a cut doorway could make buildings lose their ground shadow when seen from far away, in the
  map pictures (the new Rustboro house took it from the house across town).

## How the game places them

The [object mapping guide](../../../docs/objects.md) describes how `ObjectMap`
matches Emerald metatile patterns in `native/data/objects_bpee.json` to the models
and origins in `native/data/object_types.json`. Use those tables for outdoor
buildings. Room files can stage an outdoor preview.

| Model | Where | Origin |
|---|---|---|
| `tree` | one per 2x2 tree block, between its two trunk tiles, 0.35 into the trunk row; any turn, size 0.97-1.07 (smaller opens gaps in a forest) | the trunk's base |
| `flowers` | one per flower tile; any turn, size 0.95-1.05 | the tile's centre |
| `planter` | two east–west troughs on a single blocked General 0x007 tile, one on each half | the tile’s centre |
| `flower_box`, `flower_box_long` | one per box: Mauville 0x2b3, and 0x2b4 over 0x2bc | the middle of its one or two tiles |
| `tall_flowers_yellow`, `tall_flowers_pink` | one per tile of Mauville 0x210-0x217 or 0x208-0x20f (Verdanturf, Route 117); any turn, size 0.95-1.05 | the tile's centre |
| `hedge` | one connected piece per blocked garden hedge tile | the tile’s centre |
| `fence`, `iron_fence`, `blue_fence`, `log_fence` | one connected piece per blocked fence tile, turned to meet adjacent sections | the tile’s centre |
| `sign` | one per sign tile, facing south | the tile's centre |
| `wood_sign` | one per trainer-tips board (General 0x01b), facing south | the tile's centre |
| `puddle`, `soil_bed` | one of nine meshes (`nw`, `n` ... `se`) per tile of a puddle or berry bed, or of the bed's lower rows (`nw_low` ...) or its full corners (`nw_wide` ...), by the `piece` of its pattern; people walk over them | the tile's centre |
| `flower_shop`, `briney_cottage` | their blocks on Route 104, 6x4 and 5x4; the top row is roof | the middle of the width, 1.5 tiles north of the block's south edge |
| `sea_rock` | one per 2x2 rock block in the sea, where its four tiles meet; its tiles are drawn as water (`ground: "water"`); any turn, size 0.91-1.09, height varied independently by up to 21% | the block's middle, at the water's surface |
| `shallow_rock` | the same rock and foam without the darker water (`sea_rock#sea_rock_shallow`), at the same size, on each one-tile rock drawn into shallow water (General 0x194); its tile is drawn as shallow water (`ground: "shallow"`) | the tile's centre, at the water's surface |
| `gym` | all eight 6×5 gym blocks, door in column four of the bottom row | (3, 3) from the top left, half a tile west of the door centre |
| `gym_sign` | separate 1×2 sign pattern, even where it overlaps the gym’s southeast corner in Lavaridge | centre of the bottom tile, on the sign event |
| `birch_lab` | the lab's 7x5 block; the top row is roof the player walks behind | the middle of the 7x4 building rows |
| `pokemon_center`, `poke_mart`, `oldale_house`, `petalburg_house` | their 4x4 block; the top row is roof | the middle of the 4x3 building rows |
| `petalburg_house_wide` | Wally’s 5×4 block, with the door in the third column | the middle of the 5×3 building rows |
| `verdanturf_house`, `verdanturf_house_wide` | their 4x4 and 5x4 blocks; the top row is roof, the door in the second or third column | the middle of the width, 1.5 tiles north of the block's south edge |
| `battle_tent` | its 5x5 block in three towns, the door in the third column of the bottom row | the block's middle |
| `rustboro_*`, `devon` | each its own block in Rustboro, 5x5 to 10x9; the top row is roof | the middle of the width, 1.5 tiles north of the block's south edge |
| `rustboro_fountain` | its 3x3 block in Rustboro | the block's middle |
| `cave_entrance` | loose stones in rock and ash finishes. The terrain mesh forms the entire passage. Single-cell patterns select the cave artwork because shops also use non-animated doors | the warp tile’s centre at floor level |
| `ledges` | one piece per ledge tile (`native/src/ledges.cpp`), the one for its `LedgeShape`, turned to the way it drops; a `ledge_step` where the solved ground behind it is higher | the tile's centre |
| `stairs` | one per stairs tile, found as `stairs` objects (0x0AF and 0x0CF in `native/data/objects_bpee.json`); people stand half a tile up them (`stand_height`) | the tile's centre, at the foot of the cliff |
| `bridge` | one `planks_<edges>` per bridge tile (Route 104's dock and pond bridge), turned across the bridge's run and picked by the edges where it stops, and `ripples_<edges>` at the water's surface under it; the tiles are drawn as water below (`ground: "bridge"`) and people stand on the planks (`stand_height` 0.2, `DECK` in the script) | the tile's centre, at the tile's ground |
| `treehouse` | a kit for Fortree's six houses: `house` on the door's tile, `back`, `middle` and `front` per row of the platform, `ramp` for the ladder | `house` the door tile's centre; the platform the middle of its row; the ladder its upper tile's centre; all at the deck's height, two tiles up |
| `rope_bridge` | one `slats_<edges>` per bridge tile, `slats_low_<edges>` for the one a person stands on | the tile's centre, at the deck's height |
| `fortree_tree` | `tall` on a trunk the map shows (0x251 over 0x241), `low` where only the crown shows (0x251 over 0x25c) | the middle of the two tiles, on the ground |
| `fallarbor_house`, `_telescope`, `_ash` | their 4x4 blocks (the walls are 0x285-0x297 of the Fallarbor tileset, the ash-covered one is 0x2de-0x30f); the top row is roof, the door in the second column | the middle of the width, 1.5 tiles north of the block's south edge |
| `fallarbor_tree` | one per pair of trunk halves, also where only part of the crown shows; always the same way round, as drawn, size 0.94-1.06 | between the two trunk tiles, a little south of their middle |
| `sprout` | `ne`, `sw` or `both` for the quarters of the tile it grows in (0x29f or 0x2fc, 0x2a7 or 0x2ec, 0x29b) | the tile's centre |
| `olive_stone` | `stone` (0x219, 0x223) or `pair` (0x21a) | the tile's centre |
| `pale_stone` | one per tile, on Routes 114 and 115's pale stone (0x255) or on grass (0x26f) | the tile's centre |
| `ash_heap` | one per tile, on Route 113 (0x229); people walk through it, and a Ninja Boy hides behind its crest, only the top of the hood showing | the tile's centre |
| `crater` | its 3x3 block (0x325-0x337); people walk over it | the block's middle |
| `mossdeep_house`, `mossdeep_house_wide` | their 4x4 and 5x5 blocks (0x290-0x2a7, 0x358-0x36e); the door in the second column of the bottom row | the middle of the width, 1.5 tiles north of the block's south edge |
| `space_center` | its 9x8 block (0x3a0-0x3c5 over 0x2da-0x2ef), the door in the middle of the bottom row; the block's back rows are the launch pad | the middle of the width, 1.5 tiles north of the block's south edge |
| `mossdeep_tree` | one per pair of trunk halves (Mossdeep and Route 127), in shallow water by its trunk row alone; any turn, size 0.97-1.03 | between the two trunk tiles, a little north of their middle |
| `mossdeep_tree_big` | its 3x3 block (0x302-0x314) | a little north of the middle of its bottom row |
| `white_rock` | one per tile 0x300 | the tile's centre |
| `slateport_house`, `slateport_house_wide`, `seashore_house` | their 4x4, 6x4 and 5x4 blocks (0x2c0-0x2dc over the General tileset's 0x013-0x022); the small house's door (0x2dc) in the second column of the bottom row, the Seashore House's open doorway (0x2db) in the middle one | the middle of the width, 1.5 tiles north of the block's south edge |
| `slateport_harbor`, `_museum`, `_shipyard`, `_fan_club` | their blocks (0x295-0x2d7, 0x308-0x32c, 0x290-0x2b4, 0x240-0x262) | the middle of the width, 1.5 tiles north of the block's south edge |
| `slateport_lighthouse` | its 2 tiles wide block (0x25e and 0x25f at the foot) | the middle of its foot |
| `market_stall` | `wide` and `narrow` for the blue stalls, `gate` for the orange canopies over the ways in; people walk under all three | the middle of the width, between the front posts |
| `market_goods` | a mesh per kind of goods, `stack` and `stack_marked` for the crates two tiles tall | the tile's centre, for a stack the lower one's |
| `sailboat` | `one` (0x338-0x342) or `pair` (0x346-0x380), in the water | the middle of the hull, for a pair of the front one's |
| `parasol` | `blue`, `red` or `green`, its 2x3 block (0x2e2-0x2f7), which people walk under | the foot of the pole |
| `sun_lounger`, `air_mat` | the middle of its three tiles (0x2e9, 0x2e8), which people step up on; it reaches over the tiles north and south | that tile's middle |
| `abandoned_ship` | `ship`, its 6x2 block (0x358-0x365), in the shallows; `ramp`, the tile with the way in (0x36a), which people stand on | the ship amidships, between its two rows; the ramp the middle of its tile's far edge |
| `rowboat` | its 3x2 block (0x220-0x22a) | the middle of the trestles |
| `sea_wall` | one per wall tile, with a mesh per side of the tile it runs along (`n`, `e`, `s`, `w`) and per corner (`nw`, `ne`, `sw`, `se`); above the beach the wall and the cliff share a tile, so it stands at the height of the tile north of it | the tile's centre |
| `bollard`, `round_bush` | one per tile (0x32d, 0x243) | the tile's centre |
| `dewford_house`, `dewford_hall` | their 4x4 and 5x4 blocks (0x20b-0x227); the door (0x225) in the second or third column of the bottom row | the middle of the width, 1.5 tiles north of the block's south edge |
| `dewford_tree` | one per crown (0x219, 0x239, 0x242, 0x243, 0x247, 0x287, 0x28f) over a trunk (0x23a) or what hides it (0x243, or a house's roof); any turn, size 0.97-1.03 | the trunk tile, a little south of its middle |
| `brown_rock` | one per tile 0x0e2 of the General tileset; any turn, size 0.96-1.04 | the tile's centre |
| `lilycove_house`, `lilycove_house_wide` | their 4x3 and 5x3 blocks (0x235-0x267); the door (0x246) in the second or third column of the bottom row. The roof's far edge is drawn on the row behind, which isn't part of the block: people walk there, or it is a cliff | the middle of the width, 1.5 tiles north of the block's south edge |
| `lilycove_museum` | its 10x5 block (0x200-0x281), the landing before its door in the middle of the bottom row | the middle of the width, 1.5 tiles north of the block's south edge |
| `lilycove_museum_steps` | `upper` on its two walkable tiles (0x21a, 0x21b), with the cliff carrying on under its side walls, and `lower` on 0x221-0x224 | the middle of its own row, on the lower ground |
| `lilycove_store`, `_contest_hall`, `_motel`, `_harbor` | their blocks (0x2ed-0x30f, 0x2c0-0x2e4, 0x293-0x2bf, 0x348-0x35e) | the middle of the width, 1.5 tiles north of the block's south edge |
| `beacon` | 0x240 over 0x2a2 | the lower tile's centre |
| `pacifidlog_house` | its 3x2 block (0x211-0x21b), the door (0x21a) in the middle of the bottom row; the roof reaches over the row behind | the middle of the width, 1.5 tiles north of the block's south edge, on the raft's deck |
| `raft` | a tile of raft each (0x210-0x224, 0x248, 0x24b, and the tiles of the Pokémon Center and the sign on it), and `steps` on 0x22a | the tile's centre, at the water's surface |
| `floating_logs` | two per pair of tiles (0x250-0x262) | the pair's middle, a quarter tile to each side; moved every frame |
| `mauville_house`, `_shut`, `_iron`, `mauville_bike_shop` | their 4x4 and 5x4 blocks (0x26f-0x2ad), `_shut` on Route 118; the door (0x2ac) in the second column of the bottom row | the middle of the width, 1.5 tiles north of the block's south edge |
| `trick_house` | its 5x6 block on Route 110, the door in the middle | the same |
| `mauville_block`, `cycling_road_gate`, `winstrate_house` | their 4x5, 6x5 and 5x5 blocks (0x27e-0x2b7), in Mauville, twice on Route 110 and on Route 111; the doors are 0x289 | the same |
| `mauville_game_corner` | its 7x4 block (0x2d1-0x2ec), the way in (0x2d3) in the middle of the bottom row; the arch reaches half a tile onto the row before it | the same |
| `parked_bikes` | two per run of three tiles (0x298-0x29a) | the middle of the three tiles |
| `hot_spring` | its 6x4 block (0x2a1-0x2b5); its back row of rocks stands on the row behind (0x299-0x29d), at the foot of the cliff | the middle of the 6x5 tiles it is drawn on |
| `duckboard` | `boards` per walkable tile (0x2ae), `steps` on 0x29e and `steps_wet` on 0x29c, which come down the cliff and reach a little over the next tile, `post` on 0x24a | the tile's centre, for the steps at the foot of the cliff |
| `sand_heap` | one per 0x298, over the legs of who stands there and onto the tile south of it (0x2a0) | a little north of the edge between the two |
| `steam` | `pool_a` or `pool_b` on the water (0x2bb, 0x2bc), `sand_a` or `sand_b` on the sand (0x2b9, 0x2ba) | the tile's centre |
| `battle_dome`, `_factory`, `_pike` | their 11x12, 13x6 and 5x8 blocks on the Battle Frontier's west half, the way in in the bottom row | the middle of the width, 1.5 tiles north of the block's south edge |
| `battle_tower`, `_pyramid`, `_arena`, `_palace` | their 17x15, 13x9, 13x8 and 11x6 blocks on the east half | the same; the Palace's half a tile north of it, as its porch stands a row further out |
| `battle_arena_gate`, `frontier_arch` | the row their feet stand on (0x26a-0x26b, 0x226), as people walk under the rest | the middle of the width, half a tile north of that row |
| `frontier_house`, `_wide`, `frontier_lounge` | their 3x4 and 6x4 blocks, on both halves | the middle of the width, 1.5 tiles north of the block's south edge |
| `exchange_corner`, `ranking_hall`, `reception_gate` | their 7x4 blocks, less the gate's back row, where the road above ends | the same |
| `frontier_flag` | one per wall tile with a flag (0x3d6, 0x3f9, 0x3fd, 0x3f5), a mesh per edge the wall runs along; the cloth waves over the next tile | the tile's centre |
| `flower_trough` | a tile of trough each, of any size (0x208-0x21a, 0x2c8-0x307) | the tile's centre |
| `planter_block` | one planter beside a white block on a tile of the General tileset (0x005, 0x006), a mesh for each half it stands in | the tile's centre |
| `pokemon_league` | its 11x6 block (0x200-0x243), the door (0x21d) in the middle of the bottom row; the platform of its porch reaches over the row before it (0x223-0x227) | one and a half tiles north of the block's south edge |
| `league_gate` | `wide` on 7x5 tiles and `narrow` on 5x5 (0x248-0x26c): it stands on the last two rows, whose first and last tiles are its pillars | the middle of the last two rows |
| `cobble_wall` | one per wall tile (0x232-0x237, 0x23a, 0x263, 0x273), the piece by which neighbours are wall too | the tile's centre |
| `low_flowers_pink`, `low_flowers_yellow` | one per flower tile (0x288-0x28f and 0x298-0x29f, 0x290-0x297 and 0x2a0-0x2a7) | the tile's centre |
| `waterfall` | `brink` where the water goes over (0x0b3), `brink_w` and `brink_e` at its ends (0x0bb, 0x0bc), `sheet` per tile of the fall (0x0b9), `foam` at its foot (0x0c1); also on Routes 114 and 119 | the tile's centre |
| `weather_institute` | its 9x6 block (0x2e1-0x2d5), the door (0x2ca) in the middle of the bottom row. The bottom right tile (0x2d5) can be walked on, so it is optional in the match | the middle of the width, one and a half tiles north of the block's south edge |
| `trainer_hill` | its 5x5 block (0x39d-0x3fc) in a hollow behind the rocks; the tip of the roof on the tile north of it (0x39f) is left to the cliff | the middle of the bottom row |
| `trainer_hill_gate` | the door (0x397) in the cliff below, which the terrain cuts a way into (`"ground": "recess"`); the tiles round it (0x3ad-0x3cf) stay rock | the door tile's centre |
| `mirage_tower` | its 3x6 block (0x3d8-0x3f2), the door (0x3e4) in the middle of the bottom row. The game changes the metatiles when the tower comes and goes, and the model with them | the door tile's centre |
| `cut_tree`, `breakable_rock`, `item_ball`, `fossil`, `birch_bag`, `kecleon`, `briney_boat`, `pikachu`, `azumarill`, `zigzagoon`, `zigzagoon_olive`, `poochyena` | no tile: the object with that sprite (`godot/assets/characters/looks_bpee.json`), wherever the game has one | the tile's centre |
| `berry_<kind>`, `berry_early` | no tile: a berry tree, by what the bridge says grows there (`plants` in `looks_bpee.json`). A mesh per stage: `taller`, `flowering`, `berries`; `planted` and `sprouted` | the tile's centre |
| `safari_entrance` | its 5x6 block (0x324-0x345), up to the map's north edge; the sliding door (0x32d) in the middle of the bottom row | the door tile's centre |
| `cable_car_station` | its 6x5 block (0x220-0x245), on Route 112 and, mirrored, on Mt. Chimney | the middle of its six columns, 1.5 tiles north of its south edge |
| `cable_car` | `pylon`: three tiles, the head (0x254 or 0x255) over the shaft and the foot. `cable`: lies along x from 0 to 1, drawn out between the fastenings (`cables` in `objects_bpee.json`) | the pylon's foot; the cable's start |
| `rock_stairs` | one per 0x0E8, on Routes 111, 115 and 119, in Granite Cave and the Safari Zone, set back into its cliff like `stairs` | the tile's centre, at the foot of the cliff it climbs |
| `secret_tree` | the 2x2 block of the General tileset's 0x01e, 0x01f over 0x026, 0x027 (0x036, 0x037 with a base in it), on seven routes | the middle of the width, over the trunk |
| `secret_shrub` | `three` or `four` tiles in a row (0x270-0x272; 0x278 with a base in it), on Routes 119 and 120 | the centre of its first tile |
| `acro_rail` | `east` or `north` per tile of rail over the water, by which way the metatile's rail runs | the tile's centre |
| `sootopolis_house`, `sootopolis_tower`, each also `_shutters`, `_diamond` | their 3x3 blocks (0x204-0x23f), the door (0x21e, 0x21c) in the middle of the bottom row. The roof's back row is drawn on the cliff behind and isn't part of the block, so the cliff carries on there | the middle of the block |
| `sootopolis_wall` | a mesh per tile of wall: `end_w`, `middle`, `end_e` along the south of it, `west`, `east`, `end_s` down a side, corners (`nw_west` turns at the north-west along the tile's west side), and `steps_west`, `steps_east` beside a flight, on the ground at its head | the tile's centre |
| `sootopolis_steps` | one per tile of a flight (0x244, 0x245), set back into its cliff like `stairs` | the tile's centre, up the cliff it climbs |
| `sootopolis_gate` | its 5x2 block (0x228-0x232); people walk under it (0x229 is drawn over them) | the middle of the width, on the line between the two rows |
| `sootopolis_post` | two posts per tile (0x280) | the tile's centre |
| `lamppost` | one per 1x2 lamp pattern: the head (Rustboro 0x212 or 0x213, walkable) over the post (0x21a, blocked) | the post tile's centre |

The props (tree, flowers, planter, sign, gym_sign, sea_rock) are drawn as one MultiMesh per model, made from the first
mesh in the GLB. Each is therefore **one mesh object**, joined with `kit.join` (one surface
per material), with a strict triangle budget, since hundreds of trees are drawn at once.
The ledge kit is one GLB with a mesh per piece, named after its `LedgeShape`; WorldView3D asks
for each by name (`"overworld/ledges#straight"`) and batches it like the props. The lab is
placed as a whole scene, like the house: the building is one mesh and its chimney
another, so only the chimney carries the UVs its cement texture needs.

## Budget

| Model | Triangles | Materials | Textures |
|---|---|---|---|
| tree | at most 1,500 | 3 | none |
| flowers | at most 1,200 | 4 | none |
| planter | 1,432 per pair | 5 | none |
| hedge | 488–566 per piece, 3,128 across six meshes | 4 per piece | none |
| iron_fence | 492 straight or corner, 592 end, 692 single, 688 tee, 884 cross, 3,840 across six meshes | 1 | a palette of plain colours |
| blue_fence | 244 straight or corner, 344 end, 444 single, 316 tee, 388 cross, 1,980 across six meshes | 1 | a palette of plain colours |
| log_fence | 456 straight, end or single, 684 corner, 912 tee, 1,140 cross, 4,104 across six meshes | 2 | a palette of plain colours |
| fence | 508 straight, end or single, 776 corner, 1,016 tee, 1,256 cross | 3 per piece | none |
| sign | at most 1,500 | 6 | none |
| sea_rock | at most 1,200 | 5 | a 4x64 px fade for the darker water round it (alpha blended, like the ledges' shadow) |
| petalburg_house | 11,088 | 13 | none |
| petalburg_house_wide | 13,332 | 13 | none |
| rustboro_house, _house_wide, _school, _flats | 3,536–5,726 | 2 | a palette of plain colours |
| rustboro_cottage, _tower, _apartments | 2,750–6,026 | 2 | a palette of plain colours |
| devon | 8,684 | 1 | a palette of plain colours |
| rustboro_fountain | 6,152 | 4 | a palette of plain colours |
| flower_shop | 6,830 | 2 | a palette of plain colours |
| briney_cottage | 6,070 | 2 | a palette of plain colours |
| wood_sign | 780 | 2 | a palette of plain colours |
| puddle | at most 110 per piece, 490 across nine meshes | 2 | a palette of plain colours |
| soil_bed | at most 729 per piece, 6,336 across nineteen meshes | 1 | a palette of plain colours |
| verdanturf_house | 6,284 | 4 | a palette of plain colours |
| verdanturf_house_wide | 7,526 | 4 | a palette of plain colours |
| battle_tent | 10,682 | 3 | a palette of plain colours |
| flower_box | 2,520 | 2 | a palette of plain colours |
| flower_box_long | 4,312 | 2 | a palette of plain colours |
| tall_flowers_yellow, _pink | 692 | 1 | a palette of plain colours |
| gym | 10,922 | 12 | none |
| gym_sign | 1,088 | 5 | none |
| cave_entrance | 324 per finish | 1 per finish | a 4x64 px gradient per finish from shaded to sunlit stone |
| ledges | about 12,400 for the nine pieces (350 KiB) | 3 | the 512x256 px rock texture and a 4x64 px shadow gradient |
| stairs | 68, 5 KiB | 1 | a palette of plain colours |
| lamppost | 2,612, 58 KiB | 2 | none |
| bridge | 7,680 across 32 plank tiles (16 without posts) and 12 ripple tiles (planks 40, planks_ns 312, planks_low_ns 240, ripples_ns 152), 314 KiB | 4 | none |
| treehouse | 6,108 across five meshes, 184 KiB | 3 | two palettes of plain colours |
| fortree_tree | 4,680 across two meshes, 154 KiB | 2 | two palettes of plain colours |
| rope_bridge | 3,296 across eight meshes, 114 KiB | 2 | a palette of plain colours |
| fallarbor_house, _ash | 5,824 | 6 | a palette of plain colours |
| fallarbor_house_telescope | 7,780 | 8 | a palette of plain colours |
| fallarbor_tree | 1,330 | 1 | a palette of plain colours |
| sprout | 864 across three meshes | 1 | a palette of plain colours |
| pale_stone | 920 | 1 | a palette of its two colours |
| olive_stone | 2,383 across two meshes | 1 | a palette of its two colours |
| ash_heap | 608 | 1 | a palette of one colour |
| crater | 751 | 1 | a palette of plain colours |
| mossdeep_house | 6,780 | 6 | a palette of plain colours |
| mossdeep_house_wide | 7,024 | 6 | a palette of plain colours |
| space_center | 14,286 | 4 | two palettes of plain colours |
| mossdeep_tree | 1,469 | 1 | a palette of plain colours |
| mossdeep_tree_big | 2,310 | 1 | a palette of plain colours |
| white_rock | 920 | 1 | a palette of its two colours |
| slateport_house, _wide | 2,694–3,654 | 3 | a palette of plain colours |
| seashore_house | 3,028 | 2 | a palette of plain colours |
| slateport_harbor, _museum, _shipyard, _fan_club, _lighthouse | 1,796–4,994 | 2–3 | a palette of plain colours |
| market_stall | at most 1,428 per piece, 3,584 across three meshes | 2 | a palette of plain colours |
| market_goods | at most 1,724 per piece, 11,878 across twelve meshes | 2 | a palette of plain colours |
| sailboat | 1,742 for one, 3,484 for the pair | 2 | a palette of plain colours |
| parasol | 3,688–4,536 | 1 | a palette of plain colours |
| sun_lounger, air_mat | 4,960, 5,300 | 1 | a palette of plain colours |
| abandoned_ship | 5,995 for the ship, 320 for the ramp | 3 | a palette of plain colours |
| rowboat | 1,156 | 2 | a palette of plain colours |
| sea_wall | 56 for a side, 112 for a corner | 1 | a palette of plain colours |
| bollard | 516 | 2 | a palette of plain colours |
| round_bush | 2,117 | 1 | a palette of plain colours |
| dewford_house, _hall | 6,012–6,956 | 3 | a palette of plain colours |
| dewford_tree | 685 | 1 | a palette of plain colours |
| brown_rock | 920 | 1 | a palette of its two colours |
| lilycove_house, _wide | 3,456–4,124 | 3 | a palette of plain colours |
| lilycove_museum | 7,590 | 3 | a palette of plain colours |
| lilycove_museum_steps | 824 across two meshes | 1 | a palette of plain colours |
| lilycove_store, _contest_hall, _motel, _harbor | 3,700–5,692 | 3–4 | a palette of plain colours; the harbor's roof has a metal of its own |
| beacon | 1,112 | 2 | a palette of plain colours |
| pacifidlog_house | 10,060 with its door | 3 | a palette of plain colours |
| mauville_house, _shut, _bike_shop | 1,872–2,652 | 3–4 | a palette of plain colours |
| mauville_house_iron | 3,972 | 5 | a palette of plain colours |
| trick_house | 5,268 | 5 | a palette of plain colours |
| mauville_block, winstrate_house, cycling_road_gate | 2,536–3,998 | 2–3 | a palette of plain colours |
| mauville_game_corner | 6,538 | 5 | a palette of plain colours |
| parked_bikes | 4,624 | 3 | a palette of plain colours |
| hot_spring | 20,426 | 3 | the stones' paint and relief (768x384), drawn by its script |
| duckboard | 88–816 per piece | 1 | a palette of plain colours |
| sand_heap | 306 | 1 | none |
| steam | 400 per puff | 1 | none |
| battle_dome, _factory, _palace, _pyramid, _tower | 4,138–8,674 with their doors | 2–5 | a palette of plain colours |
| battle_pike | 10,456 | 1 | a palette of plain colours |
| battle_arena, _gate | 5,812 with its doors, 1,288 | 3, 2 | a palette of plain colours |
| frontier_house, _wide, frontier_lounge | 1,648–1,688 | 3 | a palette of plain colours |
| exchange_corner, ranking_hall, reception_gate | 2,564–3,076 | 2–3 | a palette of plain colours |
| frontier_arch | 2,572 | 1 | a palette of plain colours |
| frontier_flag | 336 per piece | 2 | a palette of plain colours; the emblem is drawn by the cloth's shader |
| flower_trough | at most 640 per piece, 3,830 across nine meshes | 1 | a palette of plain colours |
| planter_block | 760 per piece | 6 | none |
| pokemon_league | 11,944 with the door | 4 | a palette of plain colours |
| league_gate | 2,540 wide, 2,228 narrow | 2 | a palette of plain colours, and the pillars' stone (256 px with its relief), drawn by its script |
| cobble_wall | 1,117–1,625 per piece | 1 | a palette of plain colours |
| low_flowers | 768 per tile | 1 | a palette of plain colours |
| waterfall | 48–128 per tile | 1 | none (`waterfall.gdshader`, `foam.gdshader`) |
| weather_institute | 13,860 | 4 | a palette of plain colours |
| trainer_hill, trainer_hill_gate | 1,416, 318 | 3, 2 | a palette of plain colours |
| mirage_tower | 9,792 | 2 | a palette of plain colours |
| cut_tree | 2,853 | 1 | two colour ramps, 256x256 |
| breakable_rock, item_ball | 3,754, 1,376 | 1 each | a palette or a colour ramp |
| fossil | 3,514 | 2 | a palette of plain colours |
| birch_bag | 2,840 | 1 | a palette of plain colours |
| kecleon | 7,616 | 1 | a palette of plain colours |
| pikachu, azumarill, poochyena | 9,132, 10,258, 8,320 | 1 each | a palette of plain colours |
| zigzagoon, zigzagoon_olive | 10,368 each | 1 each | a palette of plain colours |
| briney_boat | 3,092 | 3 | a palette of plain colours |
| berry_<kind> | 500–5,400 a stage | 1 | a colour ramp per material, 64 px wide |
| safari_entrance | 2,550 | 3 | a palette of plain colours |
| cable_car_station | 1,786 | 4 | a palette of plain colours |
| cable_car | 1,052 for the pylon and the cable | 1 each | a palette of plain colours |
| rock_stairs | 412 | 1 | a palette of plain colours |
| secret_tree | 2,112 | 1 | a palette of plain colours |
| secret_shrub | 6,620 across two meshes | 1 | a palette of plain colours |
| acro_rail | 224 across two meshes | 1 | a palette of plain colours |
| sootopolis_house, _shutters, _diamond | 986–1,744 | 2–4 | a palette of plain colours |
| sootopolis_tower, _shutters, _diamond | 694–1,360 | 2–4 | a palette of plain colours |
| sootopolis_wall | 832 across sixteen meshes | 1 | a palette of plain colours |
| sootopolis_steps, _gate, _post | 80, 416, 304 | 1 | a palette of plain colours |
| raft | 20–366 per piece, 3,266 across twenty meshes | 2 | a palette of plain colours |
| floating_logs | 722 per log: the log, its foam and its streak | 1 | a palette of plain colours |
| building | at most ~15k | ~14 | none (the house has none either), except the lab's chimney (a 256 px cement texture) and the Pokémon Center's and Mart's Poké Ball disc (a 256 px emblem), both drawn by their scripts |

## Littleroot Town around the lab

`../interior/rooms/littleroot_town.json` puts the lab, its sign and flower bed, and the
trees of the GBA screen around the lab door together for review. Trees include the row-21
trees of the border forest. `room.py` renders it from the game camera next to the
screenshot:

```bash
blender -b --factory-startup -P tools/blender/interior/room.py -- tools/blender/interior/rooms/littleroot_town.json \
    /tmp/town --ref screenshot.png --views game,hero
```

The lab block is metatiles 0x20C-0x24B of the Petalburg secondary tileset (columns 3-9, rows
12-16 of `data/layouts/LittlerootTown/map.bin`), with the door at (7, 16), the sign at
(6, 17) and the flower bed at (3-5, 17-18). The sandy patch at (7, 17), in front of the
door, is metatile 0x201, which the game also puts in front of both houses; keep it
in the ground mapping, separate from the building mesh.

## Oldale Town

Oldale's blocks (`data/layouts/OldaleTown/map.bin`): the Pokémon Center at columns 5-8,
rows 13-16 (door (6, 16)), the Mart at 13-16, 3-6 (door (14, 6)), and two houses at 4-7,
4-7 and 14-17, 13-16 (doors (5, 7) and (15, 16)). The Center and Mart blocks are the
General tileset's, so `ObjectMap` matches them by their middle rows (the
roof row and bottom corners differ: Oldale's Center has Petalburg-tileset roof corners,
Rustboro's and Fallarbor's their own). They are modelled shallower than their three
building rows (Y -1.5 .. 1.0) with high eaves, like the lab, so that from the game camera
the wall, roof band and top take the sprite's share of the block and the back eave ends
about at its top. The Center's barrel vault rises a little above the block, as the lab's
roof does. Each roof is one colour and material: the sprite's lighter tops and darker band
are light, left to the renderer. Its corrugation is grooves pressed in every 4 sprite pixels,
front to back, the same on both buildings and on the Center's vault, and the line round the
band is one more groove; the Poké Ball is a disc on the band with the ball painted on.

## Rustboro City

Rustboro's nine buildings are seven brick blocks (`BLOCKS` in `rustboro_building.py`, one of
them used twice) and Devon's headquarters. The blocks are one kit in two finishes, sand with a
flat roof behind a parapet and slate with a flat slated roof inside a low rim, and a block is a row of
numbers: its size, its door's column and its windows. A town with similar buildings can add rows.
Tall buildings are modelled lower and deeper than the sprite's walls suggest (the
apartments stop at 6.6 tiles): at full height their roofs would reach the game's camera. The brick
and roofing marks are flat quads a hair off the surface, low in contrast, and all the plain colours
share one palette texture, so a building is two draw surfaces.

The fountain's wall is plain cut blocks: upright on both sides, under a coping that slopes both ways
from a ridge along its middle. Its water is ordinary geometry with three materials the client
animates by name: `water_pool` (level water that something falls into), `water_flow` (streams in
the air) and `water_dribble` (single drops running down stone). Any model can use them if it lays
its UVs out as the shaders of those names in `godot/assets/terrain` expect. Blender previews show them still.

Flowers sway in the game's view without anything in the model: the client leans what stands above
`sways_from` in the steps of the game's own frames ([object mapping guide](../../../docs/objects.md)).
Such a model stands upright, with single-sided materials.

## Fortree City

The town's ground is one level, a wood with leaves on the floor, and its houses stand two tiles up
in giant trees. The game draws all of that in one picture, so what is ground and what is in the air
comes from the object types (`docs/objects.md`, "Bridges with ground under them"), and the
models are hung at the deck's height: a platform's top is `z = 0` in `fortree.py`, with the
posts and the ladder below it.

All six houses are the same drawing, and only the platform's depth and the ladder differ, so they
are one kit. The house is the hut in its tree: slanting sides with a window each, wrapped poles at
the corners, the crown as its roof, and an open doorway, since the game draws no door. The crown
and the giant trees' use the same leaf function: rings of long pointed leaves.

`rope_bridge.py` is slats on two ropes, two to a tile and one more over each end. The game lowers the tile a person stands
on, so each piece has a `low` twin.

## Fallarbor Town

The three houses are one drawing in two sets of colours, so they are one script: a hut of upright
boards under a gable of barrel tiles. The sprite's yellow stripes down the roof, and those on the awning,
are light on its shape, so there are no strips on it: the tiles are one surface in one colour with round
rolls (`tiles` in `fallarbor_house.py`), a little glossy to catch the sun. Cozmo's has the telescope on
its roof, on a saddle over the ridge that is higher than the rolls and three of them wide, so that no tile
pokes through it.

A wood of `fallarbor_tree` has hundreds of trees in view, two tiles apart in rows a tile apart. So the tree
is small (one surface, 1,330 triangles), and its three cushions step back as they rise, which shows all
three from the game's camera as the sprite does. Each is a smooth clipped shape in soft clumps, not single
leaves: with leaves the trees looked like lettuces. The trees of Mt. Chimney, Jagged Pass and Route 112
are another sprite (pink evergreens) and need a model of their own.

The grey-green rocks are blocks cut by a few planes (`kit.rock`, `BOULDER` in `fallarbor_ground.py`) into large
flat faces with sharp edges. They are all one colour: a face is pale or dark by how it stands to the sun, so
turn a cut rather than tint a face.

The dug fields, the paths and the soil the crater lies in are ground classes, not models
([ground outlines](../../../docs/height-solver.md#ground-outlines)).

## Mossdeep City

The two houses are one script. Their roof is red pans under grey cover tiles, and those are two materials,
not light on one: past the ridge, where the sun is stronger, the drawing has the grey turn white and the
red turn orange. The covers run into a deep red board along the eaves. The small house's are round, since
the drawing shades them. The wide one's are flat ribs, like a corrugated sheet's (`rib`), and its
lower roof has a flat top (`DECK`) with a round pipe along each edge. The corners are grey stones with a little moss. The
orange timber is painted on the walls (`PAINT`). The smaller roof on the ridge is the same tiles again. It stands
on low upright walls (`WALL`).

The Space Center's drawing gives the front five of its eight rows. At the height that asks for, the
building is three and a half tiles deep from the game's camera, so the rest of its block is the launch
pad: the rocket and its three towers stand on the ground behind the building and show over its roof, as
drawn. People walk along the north side of the pad. The slanting streaks drawn on all its glass are
reflections, so they are left out. The upright slabs between the windows have one flat
facet at the top and one at the foot, and what is on the wall below them is flat rectangles that hardly
stand out. The rocket's towers are one red (the orange in the drawing is light) and hollow: crossed bars
the whole way up to a rim round a hole.

The trees are domes of plump round lobes in tiers (`tier` in `mossdeep_nature.py`), four on the small one
and six on the big one. The leaves are one colour, and each lobe has a dark lower lip, which draws the
scallops as the sprite's outlines do. The small tree stands in woods like Fallarbor's, so its mesh is small. Those in shallow water are their own object type, with
shallow water as their ground. The white rock is made like Fallarbor's (`kit.rock`).

Loose rocks are round boulders worn flatter along a few planes that ease into each other. Flat faces with
sharp edges in one colour look like a low-poly game's, beside cliffs that are smooth and painted.

## Slateport City

These are read by where the drawing's shadows fall, with the sun in the north west. What throws a shadow
to its right or below stands out, and what has none is paint. Each script's docstring says what was read
from its sprite. The main ones:

- **House.** The roof is one purple; its far side is only drawn paler for the sun. The round posts and the
  footing have a pale and a dark edge and stand out. The brickwork has none and is painted.
- **Harbor.** The entrance, its life ring and the band along the wall's foot throw shadows and stand out. The
  blue spots on the band and the red stripe over the door have none and are paint. The portholes are set back.
- **Museum.** The balls and the pillars throw shadows and stand out. The dashes on the roof are paint.
- **Shipyard.** Each plank has a shadow under its lower edge. From the game's camera a lap hides its own
  shadow, so there are dark gaps between the planks (`GAP`). The skylights are sunk in and reach over the ridge.
- **Market.** The paler and darker sides of the blue cloths are light on a hipped shape in one blue.

Every roof is the same at the front and the back: the ridge is in the middle and both eaves are at one height.
The drawings show far more of the front slope than of the back one, but that is the view from above, not
the roof's shape. The back edges end where the drawing ends as the game's camera sees it. A roof further back
would hide the fence, the trees or the wall behind the building.

The cliffs above the beach have height roles (`roles_bpee.json`), so the wall stands on the cliff's edge.

## Dewford Town

`dewford_house.py` is read off the Dewford tileset like Slateport's houses, by where the drawing's shadows
fall. The posts stand out of the wall and carry the beam. Everything there turns darker towards the ground,
which is light, so posts and door are one colour. The wall's lowest strip could be either, so it is flat paint.
The roof is one blue, cover tiles over flat ones that lie deeper, the same at the front and the back.

A tree is one tile wide and two tall. In a wood each crown hides the trunk behind it, so the pattern takes a
crown (0x243) as the lower tile too. The two behind the house at (7, 5) have their trunks behind its roof.

The dock (0x228-0x231) is the `bridge` type, like Route 104's.

## Lilycove City

Read by where the drawing's shadows fall, like Slateport. Each script's docstring says what was read from
its sprite. The main ones:

- **Houses.** The roof is one blue. The two pillars by the door are round and stand free of the wall. The
  strip along the wall's foot has no shadow and is painted. The motel's roofs are built by the same `Gable`.
- **Museum.** The roof's field is sunk behind its rim, and the rings on it are paint. The dashes on the
  porch's roof come back as pale ones on the floor below, so they are slots that let the light through.
- **Harbor.** The roof is level, of sheet metal folded into flat ribs. The wavy line along its front is the sheets'
  edge, over the red board that carries them.
- **Contest Hall.** The spots on the roof are pale on their lower right side, so they are dimples, not studs.
- **Department Store.** All the stripes on the wall are paint. The drawing runs out of the top of the map,
  so its roof is made up. It has two rows of arched windows closer together than drawn, which keeps it low
  enough for the landscape camera.

Every roof is the same at the front and the back.

## Pacifidlog Town

Everything floats: five huts and the Pokémon Center on rafts, joined by logs. What the drawings show:

- **Hut.** Its corners are cut off, with a stout post at each cut, and a tall opening in each slanted wall.
  The chequered posts by the door are two thin bamboo canes each. The roof is thatch in
  three rows, all one green: its front is only in the shade. Its stems are bound with rope at the top and
  end in a ball of stems. The drawing doesn't show the back: a plain wall between the same posts.
- **Raft.** The straw is one colour, and the darker lines are the grooves between reeds and bundles.
  The reeds are flat and run all the way out to the edge, cut off straight, with no frame round them. The
  raft's corners are cut off diagonally.
- **Logs.** Two by two, with a pale band cut round each end. They go under where the player stands, as in the
  game, but as bodies that sink, tilt and bob.

People, houses and signs stand at the raft's `DECK`, which is the `raft` type's `stand_height`.

## Mauville City

Read by where the drawing's shadows fall, like Slateport. Routes 110, 111 and 118 use the same parts, so
`mauville_house.py` builds their houses too, one row of `HOUSES` each. What the drawings show:

- **Violet roof.** Two flat sides of corrugated sheet metal (`kit.corrugated`, as on Lilycove's harbor): the
  pale far side and the dark strip along the eaves are only light. The Trick House has a second, smaller
  storey with the same roof.
- **Brick walls.** Round posts stand in front, and the corners are smooth piers. The bricks' joints are paint.
- **Iron walls.** Upright ribs, pinched in at even heights.
- **Flat roof.** A parapet, every other block of it a little higher, round a floor that lies lower.
- **Game Corner.** A level roof with skylights and with indents cut into its back edge, whose two ends
  slope down as the frame's corners do. Two
  frames of square light bulbs that stand out, the arch half a tile before the other. The
  dark squares on the glass are what stands inside, painted on it. The sign lies flat on the
  level top of the arch.

No drawing shows a building's back: the roofs are the same there, and the walls have no windows.

## Battle Frontier

Two maps, read by where the drawings' shadows fall, like Slateport. What they show:

- **The common buildings.** One style: an orange roof with a red front edge and four red studs, white
  corner columns, and the Frontier's emblem on a raised middle on the three big ones.
- **Tower.** The drawing runs out of the map, so its roof is made up. It stands on the map's north edge and
  is lower than drawn: from the game's camera only its front is seen.
- **Dome.** A white shell with five ribs lying over it, in an orange ring, behind two storeys of glass. Its
  sides are one long curve, widest in the middle, down to the corners of the glass.
- **Factory.** Three stacked storeys with chamfered corners. The brown and orange bands are level and
  without a shadow: paint. Its door is drawn up into the wall.
- **Pyramid.** Stepped on all four sides, with a gallery of columns in its foot.
- **Palace.** Four pyramid roofs of thatch with gilt ridges on red walls.
- **Arena.** A tiled gable roof over a timber hall with paper windows, on a railed deck. Its gate stands apart.
- **Pike.** A Seviper, its tongue the way in.

No drawing shows a building's back: the roofs are symmetrical where the shape allows it, and the walls
there are plain.

## The ledge kit

```bash
blender -b --factory-startup -P tools/blender/overworld/ledges.py                 # -> godot/assets/overworld/ledges.glb
blender -b --factory-startup -P tools/blender/overworld/ledges.py -- /tmp/out --blend /tmp/ledges.blend
blender -b --factory-startup -P tools/blender/overworld/ledges_preview.py -- /tmp/ledges \
    --layout route101|corners|kit [--ref route101.png] [--views game,close,hero]  # -> /tmp/ledges/sheet.png
```

`ledges_preview.py` lays the pieces out as WorldView3D does: Route 101's two ledges, the upper
one's corners up close, or every piece side by side.

Where the solved heights put the ground behind a ledge higher than the ground it drops to (all of
Route 112's), WorldView3D takes `ledge_step`, `ledge_step_outer` or `ledge_step_inner` instead: the
same rock, with level grass from its lip to the tile's edges, where the high ground takes over, and
closed where the run ends. A step of a whole tile is the same piece twice as tall. The rock's shades are
the kit's own mauve on the `rock` terrain style; on others `paint_rock.gdshader` gives it the style's
colours (Lavaridge's dark red, Fallarbor's olive).

Each piece is the same cross-section (`PROFILE` in `ledges.py`) swept along the tile's
ridge line, so the pieces join into a ledge of any length and shape. They are modelled
dropping south and turned by WorldView3D. The cross-section is the edge of a step down, as the
GBA draws a ledge (a band of rock with the grass right up to its top), in three parts, each
with its own material:

- the high ground: grass, WorldView3D's ground colour, level from the lip back a little and
  then easing down to the ground over a tile behind it (`HEIGHT`, `BACK`), since the game
  keeps both sides at one height. Its normals point straight up, so it lights like the flat
  ground and runs into it without a line: from the game's camera the lip looks like the edge
  of higher ground. The slope reaches into the tile behind the ledge, but not to its centre,
  where a person stands;
- the rock: a straight, sloping face about half a tile wide, as wide as the GBA's, that lies in the
  grass rather than on it: the grass hangs over its lip and grows into its foot in uneven waves
  (`lumps`). Its rocks stand side by side, each running the whole way from the lip to the foot as
  in the sprites, and are mostly paint, with hardly any relief. `ROCKS` lists a tile's three,
  uneven on purpose: evenly spaced ones look like a rope. `boulder` says which rock a point is
  on, for the mesh and for the texture the script paints (`rock_texture`), which is darkest
  in the thin shade under the hanging grass. The face is straight with a hint of a bulge:
  curved in it looks like a ditch, and rounded off at the top like a tube. `ROCK_SHADES` are the sprite's mauve browns, set to come out close to the
  sprite under the game's light;
- the soft shadow on the ground at the foot of the face: black, fading out through its alpha.
  It is alpha blended, so it darkens whatever ground it lies on, and where two pieces'
  shadows overlap around a corner they darken together instead of fighting over which is
  in front.

The rocks repeat every tile, in the mesh and in the texture. Each
piece holds whole repeats, stretched a little to fit (the inner corner's short
bend most), so they carry on from piece to piece. The rock's normals are worked out with
the ridge carried on past each port, so two pieces shade alike where they meet, and lean
towards the sky, so a ledge isn't much darker for the way it faces. Where a
piece's ridge leaves the tile it gets a cross-section face, which hides inside the
neighbour's ridge. The corners bend with a quarter-tile radius; where offsets inside a bend
would fold over themselves (the shadow inside an inner corner, the high ground inside an
outer one) they stop at a mitre instead. At the ends of a ledge (`ramp`) the step comes
down into the ground over a third of a tile: the rock's height, its reach towards the drop and
its shadow shrink together, rounded off near the tile's edge.

The face is `HEIGHT` (0.5) tall, half a step of the terrain, whose cliffs rise a tile a row; WorldView3D's ledge hop (`HopHeight`, 0.75 as on the GBA)
clears it. `godot/assets/overworld/ledges.glb.import` turns off Godot's automatic LODs for
it: simplifying the thin shadow strip punches holes in it.

## The stairs

```bash
blender -b --factory-startup -P tools/blender/overworld/stairs.py                 # -> godot/assets/overworld/stairs.glb
```

The General tileset's stairs are two metatiles in a cliff's face row: 0x0AF, the left end of
a flight, and 0x0CF, the rest of it. The grey triangle on each of 0x0AF's steps is the
cliff's shadow, left to the lighting, so both are the same model. Flights are 1 to 10 tiles
wide and 1 to 3 rows tall, so it is one tileable piece that joins side by side and stacks. It
covers its tile and rises one tile, from the foot of the cliff at its south edge to the upper
ground at its north edge, in the sprite's 2 steps (`STEPS`). The sprite's colours are the palette's: pale treads with a
darker band along the back, white nosings, blue-grey risers.

The tiles are walkable, and the heights keep them at the foot of the cliff (`face_s`), so
the object types give a `stand_height` of half a tile: people stand halfway up and walk the
flight smoothly.

## The lamp posts

```bash
blender -b --factory-startup -P tools/blender/overworld/lamppost.py              # -> godot/assets/overworld/lamppost.glb
```

Rustboro's seventeen street lamps are two metatiles of its tileset each: the head (0x212, or
0x213 over other paving) on the walkable tile behind the post (0x21a), which is blocked. The
`lamppost` pattern takes the head as an optional part, so every post is a lamp. The model
stands on the post's tile and rises 2.12, about 1.4 times the player as on the GBA, so from
WorldView3D's camera its head covers the tile behind, where the GBA draws it over people.

Its post is the sprite's parts turned on the lathe in its rows' proportions: a plinth, the
post and a ball. The head is six-sided, a lantern rather than the sprite's round globe: a
tray, frosted panes widening up to the cap, and a domed cap, under a round finial. A flat
side faces the camera, which sees a pane between two narrower ones and the roof's six faces
from above. The widths are the sprite's columns (a hexagon's from corner to corner), except
that the lantern is a little fuller and the brim a little narrower: from the game camera the
cap's top would otherwise hide the lantern that tells the lamp apart. The iron is one navy,
lighter than the sprite's so that lit and shaded it comes out between the sprite's two
darkest navies. The panes are opaque, glossy and flat, so each takes its own shade, from the
sprite's white on the lit side to its light blue.

`lamppost` is the type for any lamp post. A town whose lamp looks different gets a variant
(`lamppost.<town>`) from its own pattern or an override, with its own model.
