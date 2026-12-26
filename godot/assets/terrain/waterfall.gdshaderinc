// What the edge of a waterfall and the end of the pool above it share, so that one runs on into the other.

#include "res://assets/terrain/bank.gdshaderinc"

// the water where it leaves the pool
const vec3 POOL = vec3(0.128, 0.375, 0.606);

// The pool's bank carries on over the edge and curves out into the cliff beside the fall. `from_bank` is
// how far the tile's outer side is, and `down` how far over the edge a point is, in tiles.
vec3 pool_bank(vec3 water, vec2 pos, float from_bank, float down) {
	float over = clamp(down / 0.42, 0.0, 1.0);
	float edge = from_bank + 0.30 * over * over;
	return cut_bank(water, pos, edge, max(fwidth(edge), 0.008), 1.0);
}
