// What flies from a burst (WorldParticles): a quad turned to the camera for each. COLOR is its colour and how much
// of it shows; INSTANCE_CUSTOM its shape (ParticleShape) and how far it has turned. Lit like the ground it flies
// from, so dust isn't bright in a dark cave.
shader_type spatial;
render_mode blend_mix, depth_draw_never, cull_disabled, shadows_disabled, specular_disabled;

const int DROPLET = 0, PUFF = 1, LEAF = 2, BUBBLE = 3, STAR = 4;

varying flat int shape;

void vertex() {
	shape = int(INSTANCE_CUSTOM.x + 0.5);
	float c = cos(INSTANCE_CUSTOM.y), s = sin(INSTANCE_CUSTOM.y);
	vec2 corner = mat2(vec2(c, s), vec2(-s, c)) * VERTEX.xy * length(MODEL_MATRIX[0].xyz);
	VERTEX = (VIEW_MATRIX * vec4(MODEL_MATRIX[3].xyz, 1.0)).xyz + vec3(corner, 0.0);
	NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
	POSITION = PROJECTION_MATRIX * vec4(VERTEX, 1.0);
}

void fragment() {
	vec2 p = UV * 2.0 - 1.0;   // -1 to 1, down
	float r = length(p);
	vec3 tint = COLOR.rgb;
	float there = 1.0 - smoothstep(0.75, 1.0, r);
	if (shape == DROPLET) {
		tint = mix(tint, vec3(1.0), 1.0 - smoothstep(0.1, 0.5, length(p + vec2(0.3, 0.35))));
	} else if (shape == PUFF) {
		// a soft ball, lighter on top
		there = 1.0 - smoothstep(0.35, 1.0, r);
		tint *= 1.0 - 0.16 * smoothstep(-0.6, 0.8, p.y);
	} else if (shape == LEAF) {
		// pointed at both ends, with a paler rib
		float half_width = 0.42 * (1.0 - p.x * p.x);
		there = 1.0 - smoothstep(half_width - 0.1, half_width, abs(p.y));
		tint *= 1.0 + 0.25 * (1.0 - smoothstep(0.03, 0.1, abs(p.y)));
	} else if (shape == BUBBLE) {
		there *= max(0.18, smoothstep(0.55, 0.8, r)) + 0.9 * (1.0 - smoothstep(0.1, 0.25, length(p + vec2(0.35, 0.35))));
	} else if (shape == STAR) {
		// four thin points round a bright middle
		vec2 a = abs(p);
		there = (1.0 - smoothstep(0.02, 0.2, a.x * a.y * 3.5 + max(a.x, a.y) * 0.1)) * (1.0 - smoothstep(0.6, 1.0, r));
		EMISSION = tint;
	}
	ALBEDO = clamp(tint, 0.0, 1.0);
	ALPHA = COLOR.a * clamp(there, 0.0, 1.0);
}
