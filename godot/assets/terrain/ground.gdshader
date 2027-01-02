// The ground's look on a model that stands in it (a ledge's grass: World3D gives the
// surfaces named in GroundSurfaces this material), so it runs into the terrain around it
// without a line: the ground colour of each quarter tile (TerrainInput::ground, the
// ground classes'), blended between quarters' centres as terrain.cpp blends them, with the
// terrain's mottle and lighting (terrain.gdshader).
shader_type spatial;

#include "res://assets/terrain/ground.gdshaderinc"
#include "res://assets/lighting/sun.gdshaderinc"

// How high the flat thing on each tile lies, plus LYING_BASE; 0 for none (WorldPlan::lying).
uniform sampler2D lying : hint_default_black, filter_nearest, repeat_disable;
const float LYING_BASE = 100.0;

varying vec3 world_pos;
varying flat float foot;   // the height of the ground the model stands on

// Whether a tile with a flat thing lies at this height at a point of the ground.
bool lies(vec3 ground) {
	float height = texture(lying, ground_uv(ground)).r;
	return height > 0.0 && abs(height - LYING_BASE - foot) < 0.05;
}

// Whether a flat thing (a berry bed) lies on the ground behind this point, as the camera or the light
// sees it. The ridge of a ledge on level ground is only the model's: the game has both sides at one
// height, and shows what lies on it. A bed's soil starts half a tile inside its tiles, so the grass
// up to there stays; the shadow is left out a little further, or its soft edge darkens the soil.
bool covers_something(mat4 from_view, bool parallel, float inset) {
	vec3 ray = parallel ? -from_view[2].xyz : world_pos - from_view[3].xyz;
	if (ray.y > -0.01 || world_pos.y <= foot) return false;
	vec3 ground = world_pos + ray * (foot - world_pos.y) / ray.y;
	return lies(ground + vec3(-inset, 0.0, -inset)) && lies(ground + vec3(inset, 0.0, -inset))
			&& lies(ground + vec3(-inset, 0.0, inset)) && lies(ground + vec3(inset, 0.0, inset));
}

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	foot = MODEL_MATRIX[3].y;
}

void fragment() {
	if (covers_something(INV_VIEW_MATRIX, PROJECTION_MATRIX[3][3] > 0.5, IN_SHADOW_PASS ? 0.3 : 0.42)) discard;
	vec3 c = texture(ground_colours, ground_uv(world_pos)).rgb;
	ALBEDO = to_linear(clamp(ground_detail(c, world_pos, NORMAL, mat3(VIEW_MATRIX)), 0.0, 1.0)) * contact(world_pos);
	ROUGHNESS = 1.0;
}
