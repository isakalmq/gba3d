// The splash of a raindrop on level ground (WorldWeather): three droplets that hop up and apart, no
// ring. INSTANCE_CUSTOM: when it landed, and its size.
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled;

uniform float now;      // seconds
uniform float life;     // how long a splash lasts
uniform float opacity;

const vec2 QUAD = vec2(0.36, 0.26);   // tiles

varying float age;

void vertex() {
	age = (now - INSTANCE_CUSTOM.x) / life;
	vec2 size = age < 0.0 || age >= 1.0 ? vec2(0.0) : QUAD * INSTANCE_CUSTOM.y;
	// upright, turned to the camera
	vec3 world = MODEL_MATRIX[3].xyz + normalize(INV_VIEW_MATRIX[0].xyz) * VERTEX.x * size.x +
			normalize(INV_VIEW_MATRIX[1].xyz) * (VERTEX.y + 0.5) * size.y;
	VERTEX = (VIEW_MATRIX * vec4(world, 1.0)).xyz;
	POSITION = PROJECTION_MATRIX * vec4(VERTEX, 1.0);
}

void fragment() {
	vec2 p = vec2(UV.x - 0.5, 1.0 - UV.y) * QUAD;   // tiles from where it landed
	float m = 0.0;
	for (int i = -1; i <= 1; i++) {
		vec2 drop = vec2(float(i) * mix(0.03, 0.13, age), (0.02 + (0.62 - 0.16 * abs(float(i))) * age * (1.0 - age)));
		m = max(m, 1.0 - smoothstep(0.014, 0.026, length(p - drop)));
	}
	ALBEDO = vec3(0.88, 0.95, 1.0);
	ALPHA = opacity * m * (1.0 - age);
}
