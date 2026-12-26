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
