// The ground's look on a model that stands in it (a ledge's grass: World3D gives the
// surfaces named in GroundSurfaces this material), so it runs into the terrain around it
// without a line: the ground colour of each quarter tile (TerrainInput::ground, the
// ground classes'), blended between quarters' centres as terrain.cpp blends them, with the
// terrain's mottle and lighting (terrain.gdshader).
shader_type spatial;
render_mode diffuse_lambert, specular_disabled;

#include "res://assets/terrain/ground.gdshaderinc"


varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec3 c = texture(ground_colours, ground_uv(world_pos)).rgb;
	ALBEDO = to_linear(clamp(ground_detail(c, world_pos, NORMAL, mat3(VIEW_MATRIX)), 0.0, 1.0));
	ROUGHNESS = 1.0;
}
