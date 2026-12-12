// The ground's look on a model that stands in it (a ledge's grass: World3D gives the
// surfaces named in GroundSurfaces this material), so it runs into the terrain around it
// without a line: the ground colour of each quarter tile (TerrainInput::ground, the
// ground classes'), blended between quarters' centres as terrain.cpp blends them, with the
// terrain's mottle and lighting (terrain.gdshader).
shader_type spatial;
render_mode diffuse_lambert, specular_disabled;

#include "res://assets/terrain/ground.gdshaderinc"

// one texel per quarter tile, sRGB; texel (0, 0) is the quarter at ground_origin
uniform sampler2D ground_colours : filter_linear, repeat_disable;
uniform vec2 ground_origin;   // world X and Z of the region's north-west corner
uniform vec2 ground_size;     // the region's size, in tiles
uniform vec3 world_offset;    // as terrain.gdshader's: the mottle is drawn in world coordinates

varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec3 c = texture(ground_colours, (world_pos.xz - ground_origin) / ground_size).rgb;
	ALBEDO = to_linear(clamp(c * ground_mottle(world_pos + world_offset), 0.0, 1.0));
	ROUGHNESS = 1.0;
}
