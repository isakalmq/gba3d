// The cloth of a flag that waves in the wind: a model's material named `flag` (WorldLighting).
// It flies east from its pole in the pace of the game's own tile animation (four frames of 8), and
// carries the Battle Frontier's emblem.
// UV is the place on the cloth in tiles: how far from the pole, and how far down from a tile above
// its middle (tools/blender/overworld/frontier_props.py).
shader_type spatial;
render_mode cull_disabled;

#include "res://assets/lighting/sun.gdshaderinc"

const float SECONDS = 32.0 / 60.0;
const float WAVE = 0.92, SWING = 0.11;   // a wave's length, and how far the free end swings, in tiles
const vec2 SIZE = vec2(1.02, 0.78);
const vec3 YELLOW = vec3(0.90, 0.72, 0.14), HEM = vec3(0.62, 0.52, 0.18);
const vec3 WHITE = vec3(0.86, 0.87, 0.90), BLUE = vec3(0.45, 0.55, 0.84);

void vertex() {
	float turn = TAU * (UV.x / WAVE - TIME / SECONDS + 0.12 * (UV.y - 1.0));
	float free = smoothstep(0.0, 0.45, UV.x) * SWING;
	VERTEX.z += free * sin(turn);
	VERTEX.y += 0.25 * free * cos(turn);
	float slope = free * cos(turn) * TAU / WAVE;
	NORMAL = normalize(vec3(-slope, 0.0, 1.0));
}

// How far p is outside a disc, and outside an arc `wide` of the ring of radius r with its gap below.
float disc(vec2 p, vec2 at, float r) {
	return length(p - at) - r;
}
float arc(vec2 p, vec2 at, float r, float wide) {
	return max(abs(length(p - at) - r) - wide, at.y - 0.08 - p.y);
}

void fragment() {
	vec2 at = vec2(UV.x, 1.0 - UV.y);
	float aa = 0.7 * max(fwidth(at.x), fwidth(at.y));
	vec3 cloth = YELLOW;
	float rim = min(min(at.x, SIZE.x - at.x), 0.5 * SIZE.y - abs(at.y));
	cloth = mix(HEM, cloth, smoothstep(0.035 - aa, 0.035 + aa, rim));
	// the emblem: three discs grown together, an arc and a dot in each
	vec2 p = (at - vec2(0.52, 0.0)) / 0.33;
	vec2 low = vec2(abs(p.x), p.y);
	float soft = aa / 0.33;
	float body = min(disc(p, vec2(0.0, 0.36), 0.60), disc(low, vec2(0.55, -0.47), 0.48));
	body = min(body, max(abs(p.x) - 0.5, abs(p.y + 0.35) - 0.55));
	cloth = mix(WHITE, cloth, smoothstep(-soft, soft, body));
	float mark = min(arc(p, vec2(0.0, 0.40), 0.38, 0.07), arc(p, vec2(0.0, -0.1), 0.38, 0.07));
	mark = min(mark, min(disc(p, vec2(0.0, 0.52), 0.12), disc(p, vec2(0.0, 0.02), 0.13)));
	mark = min(mark, min(disc(low, vec2(0.52, -0.46), 0.13), max(abs(disc(low, vec2(0.55, -0.47), 0.3)) - 0.06, 0.2 - low.x)));
	cloth = mix(BLUE, cloth, smoothstep(-soft, soft, max(mark, body)));
	ALBEDO = cloth;
	ROUGHNESS = 1.0;
}
