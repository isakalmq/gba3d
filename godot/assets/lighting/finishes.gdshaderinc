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

// Stone painted as the terrain's cliffs are (terrain.gdshader): a pale top that breaks off into dark
// sides, broad planes a shade apart, a few cracks between them and flecks where the sun catches it.
// Drawn from the world position, so no two rocks of one model look the same.
// The palette's two cells are the top's colour and the sides' (kit.stone).
vec3 finish(vec3 colour, vec2 uv, vec3 at, vec3 normal) {
	vec3 p = at + 0.10 * vec3(vnoise(at * 4.0), vnoise(at * 4.0 + 5.0), vnoise(at * 4.0 + 9.0));
	vec3 q = vec3(p.x + 0.52 * p.z, p.y * 0.8, p.z - 0.46 * p.x);
	float broad = vnoise(q * 3.1), fine = vnoise(q * 7.3);
	float top = smoothstep(0.30, 0.72, normal.y + 0.30 * (broad - 0.5) + 0.16 * (fine - 0.5));
	vec3 sides = colour * textureLod(paint_map, vec2(0.75, 0.5), 0.0).rgb / textureLod(paint_map, vec2(0.25, 0.5), 0.0).rgb;
	vec3 stone = mix(sides, colour, top);
	float plane = smoothstep(0.44, 0.52, broad) + smoothstep(0.60, 0.68, vnoise(q * 3.1 + 11.0));
	stone *= 0.90 + 0.095 * plane;
	float crack = abs(vnoise(q * 2.7 + 23.0) - 0.5);
	stone *= 1.0 - 0.16 * (1.0 - smoothstep(0.012, 0.045, crack)) * smoothstep(0.35, 0.6, fine);
	float sunlit = smoothstep(0.80, 0.97, dot(normal, normalize(vec3(-0.45, 0.85, 0.1))));
	return stone * (1.0 + 0.08 * sunlit * smoothstep(0.45, 0.6, fine));
}
#endif
