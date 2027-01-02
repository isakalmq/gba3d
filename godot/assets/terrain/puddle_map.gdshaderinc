// Which tiles of the map are puddles (WorldTerrain): one texel a tile of the grid, 1 where there is one. The
// grid's first tile is grid_offset before the map's.

#include "res://assets/terrain/puddle_outline.gdshaderinc"

uniform sampler2D puddles : hint_default_black, filter_nearest, repeat_disable;
uniform float grid_offset;

bool puddle_at(ivec2 tile) {
	ivec2 size = textureSize(puddles, 0);
	return texelFetch(puddles, clamp(tile, ivec2(0), size - 1), 0).r > 0.5;
}

// The tiles around the mesh's own, so that puddles which overlap at a corner join.
Around around_tile(ivec2 tile) {
	return Around(bvec4(puddle_at(tile + ivec2(-1, 0)), puddle_at(tile + ivec2(1, 0)),
	                    puddle_at(tile + ivec2(0, -1)), puddle_at(tile + ivec2(0, 1))),
	              bvec4(puddle_at(tile + ivec2(-1, -1)), puddle_at(tile + ivec2(1, -1)),
	                    puddle_at(tile + ivec2(-1, 1)), puddle_at(tile + ivec2(1, 1))));
}
