// A puddle in the grass: the material named `water_puddle` of a model that lies in the terrain
// (WorldTerrain::grounded). The lawn runs on over the mesh as on the terrain around it and hangs over the
// bank in blades, damp and darker by the water, with a strip of bare wet soil between. By the edge of the
// puddle's tiles it is the terrain's own lawn again: a pond's bank may start there.
shader_type spatial;

#include "res://assets/terrain/ground.gdshaderinc"
#include "res://assets/terrain/puddle.gdshaderinc"
#include "res://assets/terrain/reflection.gdshaderinc"
varying float dry;
#define WATER_DRY dry
#include "res://assets/lighting/sun.gdshaderinc"

// One texel a tile of the grid, 1 where there is a puddle; its first tile is grid_offset before the map's.
uniform sampler2D puddles : filter_nearest, repeat_disable;
uniform float grid_offset;

varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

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

void fragment() {
	vec2 p = place_in_tile(UV);
	Around near = around_tile(ivec2(round(world_pos.xz - p - 0.5 + grid_offset)));
	vec2 at = world_pos.xz + world_offset.xz;
	float pixel = max(length(dFdx(at)), length(dFdy(at)));
	float aa = max(pixel, 0.006);
	float off = stray(at) - INSET;
	float outline = inside_outline(p, near);
	float shore = outline + off;
	float behind = inside_outline(p - vec2(0.0, 0.15), near) + off;

	float soil = smoothstep(-aa, aa, shore);
	vec3 water = still_water(at, world_pos.xz, shore, behind);
	water = over_bed(mirrored_people(water, water, SCREEN_UV, at, world_pos.y, 1.0, 0.0), at, shore);
	vec3 puddle = mix(wet_soil(at, shore), water, soil);
	dry = 1.0 - soil;

	// the lawn, as the terrain has it, and the blades it hangs over the soil
	vec3 normal = NORMAL;
	vec3 lawn = ground_detail(texture(ground_colours, ground_uv(world_pos)).rgb, world_pos, normal, mat3(VIEW_MATRIX));
	const float STEP = 0.02;
	vec2 gradient = vec2(inside_outline(p + vec2(STEP, 0.0), near), inside_outline(p + vec2(0.0, STEP), near)) - outline;
	float ragged = vnoise(vec3(at.x * 8.0, 0.0, at.y * 8.0)) - 0.5;
	float blades = 0.24 * grass_fringe(at * 1.35, gradient, pixel, ragged);
	float root = shore + soil_width(at);
	float ends = smoothstep(0.0, 0.04, outline);
	float grass = 1.0 - ends * smoothstep(-aa, aa, root - blades);
	puddle *= 1.0 - 0.3 * (1.0 - smoothstep(0.0, 0.05, root - blades));   // under the blades
	lawn *= 1.0 - vec3(0.12, 0.07, 0.10) * ends * smoothstep(-0.13, 0.0, root);
	lawn += vec3(0.07, 0.05, -0.02) * smoothstep(0.01, 0.06, root) * grass;   // their tips
	ALBEDO = mix(puddle, to_linear(clamp(lawn, 0.0, 1.0)) * contact(world_pos), grass);
	NORMAL = normalize(mix(NORMAL, normal, grass));
	dry = max(dry, grass);
	ROUGHNESS = 1.0;
}
