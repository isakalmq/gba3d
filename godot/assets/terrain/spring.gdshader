// The water of a hot spring: a model's material named `water_spring` (WorldLighting), in the pale
// blue the game gives it, with the simple lines of the ponds and puddles.
// UV.x is the distance from the rocks round it in tiles, up to 0.55
// (tools/blender/overworld/hot_spring.py).
shader_type spatial;

#include "res://assets/lighting/sun.gdshaderinc"

const vec3 EDGE = vec3(0.33, 0.55, 0.70), MIDDLE = vec3(0.42, 0.62, 0.745), PALE = vec3(0.70, 0.82, 0.86);

varying vec3 world;

float seed(vec2 cell) {
	return fract(sin(dot(cell, vec2(12.9898, 78.233))) * 43758.5453);
}

void vertex() {
	world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float sway = sin(world.x * 3.1 + TIME * 0.9) + sin(world.z * 3.7 - TIME * 1.1);
	vec3 water = mix(EDGE, MIDDLE, smoothstep(0.05, 0.4, UV.x + 0.03 * sway));
	float aa = fwidth(UV.x);
	// the line that laps at the rocks
	water = mix(water, PALE, 0.55 * (1.0 - smoothstep(0.012, 0.028 + aa, abs(UV.x - 0.11 - 0.015 * sway))));
	// slow rings where bubbles come up, now here and now there
	vec2 cell = floor(world.xz * 0.9), from = fract(world.xz * 0.9) - 0.5;
	float turn = TIME * 0.3 + seed(cell) * 9.0;
	float age = fract(turn), r = seed(cell + 0.37 * floor(turn));
	from -= 0.4 * (vec2(r, fract(r * 57.0)) - 0.5);
	float ring = abs(length(from) - 0.03 - 0.24 * sqrt(age)) / 0.9;
	float wide = fwidth(world.z);
	water = mix(water, PALE, 0.6 * step(0.72, fract(r * 13.0)) * (1.0 - age) * smoothstep(0.0, 0.05, age) *
			smoothstep(0.1, 0.25, UV.x) *
			(1.0 - smoothstep(0.010, 0.022 + wide, ring)));
	ALBEDO = water;
	ROUGHNESS = 1.0;
}
