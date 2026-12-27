// A puddle on the grass: a model's material named `water_puddle` (WorldLighting), in the light
// blue the game gives it, with the simple pale lines of the ponds (water.gdshader).
// UV.x is the distance from the bank in tiles, up to the 0.36 its meshes go to
// (tools/blender/overworld/ground_patches.py).
shader_type spatial;

#define WATER_DRY 0.0
#include "res://assets/lighting/sun.gdshaderinc"
#include "res://assets/terrain/clouds.gdshaderinc"

const vec3 EDGE = vec3(0.28, 0.51, 0.68), MIDDLE = vec3(0.25, 0.48, 0.66), PALE = vec3(0.52, 0.70, 0.80);

varying vec3 world;

void vertex() {
	world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float sway = sin(world.x * 4.1 + TIME * 0.9) + sin(world.z * 5.3 - TIME * 1.1);
	vec3 water = mix(EDGE, MIDDLE, smoothstep(0.0, 0.3, UV.x));
	float aa = fwidth(UV.x);
	// the line that laps along the bank
	water = mix(water, PALE, 0.6 * (1.0 - smoothstep(0.012, 0.026 + aa, abs(UV.x - 0.075 - 0.012 * sway))));
	// a few short glints that drift over the middle
	vec2 p = world.xz * vec2(1.3, 3.1) + vec2(TIME * 0.05, 0.12 * sin(world.x * 3.0 + TIME * 0.5));
	vec2 cell = floor(p), q = fract(p) - 0.5;
	float r = fract(sin(dot(cell, vec2(12.9898, 78.233))) * 43758.5453);
	float dash = (1.0 - smoothstep(0.05, 0.12, abs(q.y))) * (1.0 - smoothstep(0.12, 0.3, abs(q.x)));
	water = mix(water, PALE, 0.55 * dash * step(0.62, r) * smoothstep(0.14, 0.3, UV.x));
	vec4 sky = mirrored_clouds(world.xz + vec2(0.012 * sin(world.z * 5.0 + TIME * 1.1), 0.0));
	ALBEDO = mix(water, sky.rgb, sky.a);
	ROUGHNESS = 1.0;
}
