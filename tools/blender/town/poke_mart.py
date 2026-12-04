# Petalburg City's Poké Mart: the Pokémon Center's building (pokemon_center.py) with a lower
# roof in blue stripes, a blue band and a blue-and-white ball, and "MART" on the sign:
#
#   blender -b --factory-startup -P tools/blender/town/poke_mart.py [-- OUTDIR] [--blend FILE]
#
# writes godot/assets/town/poke_mart.glb. The body, door, sign and roof shapes come from
# pokemon_center.py; only the Variant below differs (decomp metatiles 030-033, 038-03B,
# 041-043): the ridge is 0.9 above the eaves instead of 1.2, the stripes are #73bdf6 light and
# #62a4de mid with #4a73ac seams, the band is #4a73ac, and the ball's ring is #dee6ee/#bdcde6
# round a #73bdf6 centre.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pokemon_center  # noqa: E402

MART = pokemon_center.Variant(
    "poke_mart", "MART", 0.9, ("blue_l", "blue_m", "blue_d", "blue_d"), "blue_d",
    ball=("blue_m", "blue_l", "blue_l", "ring_hi", "blue_m"))

if __name__ == "__main__":
    pokemon_center.build(MART)
