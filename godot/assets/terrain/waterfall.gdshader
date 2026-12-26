// The sheet of a waterfall: a model's material named `water_fall` (WorldLighting), in the bands the
// game draws, which get paler down to a scalloped white lip with a dark line of shade under it, and
// run down a tile in about a second as its tileset animation does. They are laid out by height, so
// they carry on from tile to tile. UV.y is how far down its tile a point is, from 0 to 1. UV.x is 0,
// but on the tile the water goes over the edge of it is 1 and how far the point is from the pool's
// bank, in tiles (tools/blender/overworld/waterfall.py).
shader_type spatial;
render_mode cull_disabled;

#include "res://assets/lighting/sun.gdshaderinc"
#include "res://assets/terrain/waterfall.gdshaderinc"

const vec3 DEEP = vec3(0.075, 0.20, 0.44), WATER = vec3(0.125, 0.30, 0.55), LIGHT_WATER = vec3(0.24, 0.43, 0.64);
const vec3 PALE = vec3(0.42, 0.58, 0.70), WHITE = vec3(0.70, 0.78, 0.82);

varying vec3 world;

float seed(float n) {
	return fract(sin(n * 12.9898) * 43758.5453);
}

float wander(float x) {
	float i = floor(x), f = fract(x);
	return mix(seed(i), seed(i + 1.0), f * f * (3.0 - 2.0 * f));
}

void vertex() {
	world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	// each band's lip hangs in round drops half a tile wide, a little uneven along the fall
	float drop = abs(sin(world.x * 6.283 + 0.5 * sin(world.x * 2.1)));
	float uneven = 0.16 * (wander(world.x * 1.3 + 5.0) - 0.5);
	float at = fract(-world.y - TIME * 0.94 - 0.075 * drop - uneven);   // 0 at a band's top to 1 at its lip
	float aa = min(fwidth(world.y) + 0.012, 0.08);
	float inner = at + 0.05 * drop;   // the bands above the lip run straighter
	vec3 water = mix(DEEP, WATER, smoothstep(0.02, 0.16, at));
	water = mix(water, LIGHT_WATER, smoothstep(0.42 - aa, 0.42 + aa, inner));
	water = mix(water, WATER, smoothstep(0.55 - aa, 0.55 + aa, inner) * (1.0 - smoothstep(0.65 - aa, 0.65 + aa, inner)));
	water = mix(water, PALE, smoothstep(0.80 - aa, 0.80 + aa, inner));
	water = mix(water, WHITE, smoothstep(0.90 - aa, 0.90 + aa, at) * (1.0 - smoothstep(1.0 - aa, 1.0, at)));
	// thin streaks run down through all of it
	float streak = wander(world.x * 9.0) * wander(world.x * 23.0 + 3.0) * wander(world.y * 0.8 + TIME * 0.75 + 7.0 * seed(floor(world.x * 9.0)));
	water = mix(water, PALE, 0.35 * smoothstep(0.22, 0.5, streak));
	// the edge it goes over: smooth water with one bright line along it
	float down = UV.y, wave = 0.02 * sin(world.x * 5.0 + TIME * 2.0);
	vec3 edge = mix(POOL, LIGHT_WATER, smoothstep(0.0, 0.34, down + wave));
	edge = mix(edge, WHITE, 1.0 - smoothstep(0.05, 0.06 + fwidth(down), abs(down + wave - 0.55)));
	float brink = min(UV.x, 1.0);
	water = mix(water, edge, brink * (1.0 - smoothstep(0.66, 0.86, down + wave)));
	if (brink > 0.5) water = pool_bank(water, world.xz, UV.x - 1.0, down);
	ALBEDO = water;
	ROUGHNESS = 1.0;
	// lit as one, whichever way the sheet bends
	NORMAL = normalize(mat3(VIEW_MATRIX) * vec3(0.0, 1.0, 0.5));
}
