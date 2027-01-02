// A puddle with no ground to lie in: a model's material named `water_puddle` (WorldLighting) on a map whose
// ground isn't drawn, and in the model viewer. It ends at its strip of wet soil. puddle_ground.gdshader
// is the one in the grass.
shader_type spatial;

#define WATER_DRY 0.0
#include "res://assets/lighting/sun.gdshaderinc"
#include "res://assets/terrain/puddle.gdshaderinc"

varying vec3 world;

void vertex() {
	world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	Around near = around_piece(UV);
	vec2 p = place_in_tile(UV);
	float off = stray(world.xz) - INSET;
	float shore = inside_outline(p, near) + off;
	float behind = inside_outline(p - vec2(0.0, 0.15), near) + off;
	if (shore < -soil_width(world.xz)) discard;
	vec3 water = over_bed(still_water(world.xz, world.xz, shore, behind), world.xz, shore);
	ALBEDO = mix(wet_soil(world.xz, shore), water, smoothstep(-0.01, 0.01, shore));
	ROUGHNESS = 1.0;
}
