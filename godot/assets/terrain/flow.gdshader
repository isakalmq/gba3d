// Water in the air or running over an edge, drawn as a few plump streams with white strokes
// running down them: a model's material named `water_flow` (WorldLighting). UV.x counts the
// streams across the sheet and UV.y is the time a drop takes to get there, in seconds
// (tools/blender/overworld/rustboro_fountain.py), so a stroke that moves along it at one
// second per second speeds up as it falls, as water does. UV2.x is half a stream's width as a
// share of its place round the sheet: about 0.42 for a full flow, less for trickles.
shader_type spatial;
render_mode cull_disabled, depth_draw_never;

#include "res://assets/lighting/sun.gdshaderinc"

float hash(float n) {
	return fract(sin(n * 12.9898) * 43758.5453);
}

void fragment() {
	float stream = floor(UV.x);
	float across = abs(fract(UV.x) - 0.5);
	float own = hash(stream + 3.0);
	float t = UV.y - TIME;
	// widest at the edge it leaves: full streams are one sheet there
	float width = UV2.x * (mix(1.25, 0.95 + 0.12 * own, smoothstep(0.1, 0.5, UV.y)) + 0.08 * sin(t * 9.0 + own * 40.0));
	float aa = fwidth(UV.x);
	float body = 1.0 - smoothstep(width - aa, width + aa, across);
	// strokes with round ends, out of step from stream to stream
	float beat = t * 1.7 + own * 5.0;
	float along = abs(fract(beat) - 0.5) / 0.33;
	float stroke = 1.0 - smoothstep(0.8, 1.0, along * along + pow(across / (0.37 * UV2.x), 2.0));
	ALBEDO = mix(vec3(0.62, 0.71, 0.75), vec3(0.84, 0.88, 0.90), stroke);
	ALPHA = body * mix(0.72, 0.95, stroke);
	// lit from above whichever way the sheet faces: water shines through
	NORMAL = normalize(mat3(VIEW_MATRIX) * vec3(0.0, 1.0, 0.35));
	ROUGHNESS = 1.0;
}
