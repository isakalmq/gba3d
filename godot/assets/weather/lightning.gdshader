// A lightning bolt (WorldLightning): a white core in a blue glow, and a round glow where it hits.
shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, shadows_disabled, fog_disabled;

uniform float strength;   // 1 as it strikes, 0 burnt out

const vec3 GLOW = vec3(0.35, 0.55, 1.0);

void fragment() {
	float middle = 1.0 - abs(2.0 * UV.x - 1.0);
	float core = smoothstep(0.76, 0.88, middle);
	float halo = middle * middle * middle * 0.6;
	float round_glow = max(0.0, 1.0 - length(2.0 * UV - 1.0));
	vec3 stroke = (vec3(core) + GLOW * halo) * COLOR.r;
	vec3 hit = GLOW * round_glow * round_glow * 1.1;
	ALBEDO = mix(stroke, hit, step(0.5, COLOR.g));
	ALPHA = strength;
}
