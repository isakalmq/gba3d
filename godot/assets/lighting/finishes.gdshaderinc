// How the finishes every model shares look: finish(colour, uv, world position, world normal).
// The model gives the colour, one of the defines here the rest (tools/blender/interior/finish.py).

float finish_hash(vec2 p) {
	return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453);
}

float finish_noise(vec2 p) {
	vec2 cell = floor(p), f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(finish_hash(cell), finish_hash(cell + vec2(1.0, 0.0)), f.x),
			mix(finish_hash(cell + vec2(0.0, 1.0)), finish_hash(cell + vec2(1.0, 1.0)), f.x), f.y);
}

#ifdef WOOD
// Darker and paler lines along the grain. V runs across it, in tiles (finish.py's lay_grain).
const float GRAIN = 20.0; // lines to a tile, about

vec3 finish(vec3 colour, vec2 uv, vec3 at, vec3 normal) {
	float across = uv.y * GRAIN;
	// the lines waver along the board, and differ from one board to the next
	float along = dot(at, vec3(1.0, 1.0, 1.0));
	float line = finish_noise(vec2(across + 0.5 * finish_noise(vec2(along * 1.7, 4.0)), along * 0.55));
	float near = 1.0 - smoothstep(0.35, 0.9, fwidth(across));
	float dark = smoothstep(0.60, 0.78, line), pale = 1.0 - smoothstep(0.18, 0.36, line);
	return colour * (1.0 + near * (0.07 * pale - 0.15 * dark));
}
#endif

#ifdef SHEEN
// A band of sky down the upper left of what is round, and the ground's shade below. It comes from
// far enough to the side that no flat roof or wall turns pale all over:
// broad and faint through paint, narrow and bright on bare metal.
const vec3 SHINE_FROM = vec3(-0.62, 0.55, 0.55);

vec3 finish(vec3 colour, vec2 uv, vec3 at, vec3 normal) {
	float turned = dot(normal, normalize(SHINE_FROM));
	float shine = smoothstep(SHINE_START, 1.0, turned);
	float under = smoothstep(0.1, -0.7, normal.y);
	return mix(colour * (1.0 - SHADE * under), vec3(0.95, 0.98, 1.0), SHEEN * shine);
}
#endif

#ifdef STONE
#include "res://assets/terrain/noise.gdshaderinc"

// Rough, matte stone in the colours of the terrain's cliffs: a pale top that breaks off raggedly into
// dark sides, with pits and grit all over. It has no highlights: a soft one makes it look like clay.
// Drawn from the world position, so no two rocks of one model look the same.

float stone_height(vec3 p) {
	return 0.70 * vnoise(p * 6.5) + 0.30 * vnoise(p * 15.0 + 3.7);
}

// The world normal of the rough surface, on which the light breaks up. `pixel`: a pixel's size there.
vec3 stone_normal(vec3 p, vec3 normal, float pixel) {
	const float along = 0.012;
	float here = stone_height(p);
	vec3 slope = vec3(stone_height(p + vec3(along, 0.0, 0.0)), stone_height(p + vec3(0.0, along, 0.0)),
			stone_height(p + vec3(0.0, 0.0, along))) - here;
	slope *= 0.09 / along * (1.0 - smoothstep(0.03, 0.10, pixel));
	return normalize(normal - (slope - normal * dot(slope, normal)));
}

// The palette's two cells are the top's colour and the sides' (kit.stone).
vec3 finish(vec3 colour, vec2 uv, vec3 at, vec3 normal) {
	float near = 1.0 - smoothstep(0.03, 0.08, length(fwidth(at)));
	float broad = vnoise(at * 5.0), chip = vnoise(at * 13.0 + 2.3), grit = vnoise(at * 24.0);
	float top = smoothstep(0.42, 0.72, normal.y + 0.16 * (broad - 0.5) + 0.20 * (chip - 0.5) + 0.20 * (grit - 0.5));
	vec3 sides = colour * textureLod(paint_map, vec2(0.75, 0.5), 0.0).rgb / textureLod(paint_map, vec2(0.25, 0.5), 0.0).rgb;
	vec3 stone = mix(sides, colour, 0.12 + 0.80 * top);
	// worn patches a shade darker, pits and pale grains
	stone *= 1.0 - 0.09 * smoothstep(0.50, 0.62, vnoise(at * 8.0 + 11.0));
	stone *= 1.0 - near * 0.14 * smoothstep(0.67, 0.77, 0.6 * chip + 0.4 * grit);
	return stone * (1.0 + near * 0.09 * smoothstep(0.62, 0.74, 0.35 * broad + 0.65 * vnoise(at * 19.0 + 5.0)));
}
#endif
