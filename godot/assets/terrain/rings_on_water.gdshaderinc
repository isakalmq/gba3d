// Keeps the rings on water (ripples.gdshader, rain_ring.gdshader) inside what is drawn as water: the coast
// of water one can surf on, or a puddle's own waterline. WorldMarks' keep_to_water sets the uniforms.

#include "res://assets/terrain/puddle_map.gdshaderinc"

// The water's coast, with the water material's values (water.gdshader).
uniform sampler2D shore : filter_linear, repeat_disable;
uniform float reach;
uniform float inland;
uniform float samples_per_tile;
uniform bool has_shore = false;
uniform vec3 world_offset;   // as the puddles' material has it
uniform bool has_puddles = false;   // on this map

// How much of a ring shows at `place` on the map (0-1). `open` is for the water one can surf on.
float on_water(vec2 place, bool open) {
	if (open) {
		if (!has_shore) return 1.0;
		vec2 uv = ((place + grid_offset) * samples_per_tile + 0.5) / vec2(textureSize(shore, 0));
		return smoothstep(0.1, 0.22, texture(shore, uv).r * (reach + inland) - inland);   // short of the foam
	}
	if (!has_puddles) return 1.0;
	ivec2 tile = ivec2(floor(place + grid_offset));
	if (!puddle_at(tile)) return 0.0;
	float shore_line = inside_outline(fract(place + grid_offset) - 0.5, around_tile(tile)) + stray(place + world_offset.xz) - INSET;
	return smoothstep(0.015, 0.075, shore_line);
}
