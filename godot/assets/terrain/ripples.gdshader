// A ripple spreading on calm water where someone moved (Snapshot::marks), on a quad two
// tiles wide, drawn by WorldView3D. INSTANCE_CUSTOM: progress (0 to 1 through its life),
// opacity. Two light rings, the second following the first.
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled;

varying vec4 mark;
varying vec2 local;   // on the quad, -0.5 to 0.5: x east, y south

void vertex() {
	mark = INSTANCE_CUSTOM;
	local = VERTEX.xz;
}

float ring(float d, float r, float width) {
	return r <= 0.0 ? 0.0 : 1.0 - smoothstep(0.0, width, abs(d - r));
}

void fragment() {
	float d = length(local) * 2.0;   // in tiles from the middle
	float t = mark.x;
	float grow = 1.0 - (1.0 - t) * (1.0 - t);
	float r = mix(0.15, 0.95, grow);
	float m = max(ring(d, r, 0.05), 0.6 * ring(d, r - 0.3, 0.04));
	ALBEDO = vec3(0.86, 0.95, 1.0);
	ALPHA = 0.55 * m * mark.y;
}
