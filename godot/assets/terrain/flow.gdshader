// Water in the air or running down something: a model's material named `water_flow`
// (WorldLighting). UV.x goes once round the sheet and UV.y is the time a drop takes to get
// there, in seconds (tools/blender/overworld/rustboro_fountain.py), so what moves along it at
// one second per second speeds up as it falls, as water does.
shader_type spatial;
render_mode cull_disabled, depth_draw_never;

#include "res://assets/lighting/sun.gdshaderinc"

// Noise that repeats once round, across `cells` cells.
float streaks(vec2 p, float cells) {
	vec2 i = floor(p), f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	vec2 x = mod(vec2(i.x, i.x + 1.0), cells);
	float row = mod(i.y, 251.0);
	vec4 h = fract(sin(vec4(x, x) * 12.9898 + vec4(row, row, row + 1.0, row + 1.0) * 78.233) * 43758.5453);
	return mix(mix(h.x, h.y, f.x), mix(h.z, h.w, f.x), f.y);
}

void fragment() {
	float t = UV.y - TIME;
	// strands that keep their place, and the lumps of water that run down them
	float strand = streaks(vec2(UV.x * 64.0, t * 1.3), 64.0);
	float lumps = streaks(vec2(UV.x * 90.0, t * 7.0), 90.0);
	float body = 0.62 * strand + 0.5 * lumps;
	// the sheet tears into drops as it falls
	float torn = smoothstep(0.05, 0.6, UV.y);
	float cover = smoothstep(mix(0.20, 0.50, torn), mix(0.62, 0.80, torn), body);
	ALBEDO = mix(vec3(0.66, 0.80, 0.82), vec3(0.95, 0.98, 0.98), smoothstep(0.5, 0.8, body));
	ALPHA = cover * 0.8;
	// lit from above whichever way the sheet faces: water shines through
	NORMAL = normalize(mat3(VIEW_MATRIX) * vec3(0.0, 1.0, 0.35));
	ROUGHNESS = 1.0;
}
