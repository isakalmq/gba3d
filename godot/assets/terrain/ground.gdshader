// The ground's look on a model that stands in it (a ledge's grass: World3D gives the
// surfaces named in GroundSurfaces this material), so it runs into the terrain around it
// without a line: the ground colour of each quarter tile (TerrainInput::ground, the
// ground classes'), blended between quarters' centres as terrain.cpp blends them, with the
// terrain's mottle and lighting (terrain.gdshader), and the shade of the rock around it.
shader_type spatial;

#include "res://assets/terrain/ground.gdshaderinc"
#include "res://assets/lighting/sun.gdshaderinc"

varying vec3 world_pos;
// gba3d::model_shade: each tile's own samples, from edge to edge
uniform sampler2D model_shade : hint_default_black, filter_linear, repeat_disable;

float rock_shade(vec2 p) {
	vec2 samples = vec2(textureSize(model_shade, 0)) / ground_size;
	vec2 tile = clamp(floor(p), vec2(0.0), ground_size - 1.0);
	vec2 at = tile * samples + 0.5 + clamp(p - tile, 0.0, 1.0) * (samples - 1.0);
	return 0.68 * textureLod(model_shade, at / (ground_size * samples), 0.0).r;
}

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec3 c = texture(ground_colours, ground_uv(world_pos)).rgb;
	ALBEDO = to_linear(clamp(ground_detail(c, world_pos, NORMAL, mat3(VIEW_MATRIX)), 0.0, 1.0)) * contact(world_pos);
	ALBEDO *= skylight(rock_shade(world_pos.xz - ground_origin));
	ROUGHNESS = 1.0;
}
