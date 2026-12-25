// A puff of steam: a model's material named `steam` (WorldLighting). It rises, spreads into its
// lobes and breaks up, over and over, at the pace of the game's tile animation (four frames of
// 16). The mesh is the puff at its widest: UV is where a lobe's middle is, east and south, UV2.x
// how high, and UV2.y where in the animation it starts (tools/blender/overworld/hot_spring.py).
shader_type spatial;
render_mode unshaded;

const float SECONDS = 64.0 / 60.0;
const float RISE = 0.5;   // how far, in tiles
const vec2 SPOT = vec2(0.25, 0.22);   // where in its tile it comes up

varying float up;

void vertex() {
	float t = fract(TIME / SECONDS + UV2.y);
	vec3 middle = vec3(UV.x, UV2.x, UV.y);
	vec3 out_of = VERTEX - middle;
	float spread = smoothstep(0.1, 0.75, t);
	float size = smoothstep(0.0, 0.35, t) * (1.0 - smoothstep(0.62, 1.0, t));
	vec3 at = vec3(mix(SPOT.x, middle.x, spread), middle.y, mix(SPOT.y, middle.z, spread));
	VERTEX = at + out_of * size * (IN_SHADOW_PASS ? 0.0 : 1.0) + vec3(0.0, 0.08 + RISE * t, 0.0);
	up = NORMAL.y;
}

void fragment() {
	ALBEDO = mix(vec3(0.66, 0.74, 0.82), vec3(0.95, 0.97, 0.98), smoothstep(-0.6, 0.3, up));
}
