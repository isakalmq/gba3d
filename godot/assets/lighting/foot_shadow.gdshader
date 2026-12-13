// A small, soft patch under the feet, independent of the direction of the sun.
// Multiplication leaves the grass, floorboards and indoor floor shading visible.
shader_type spatial;
render_mode unshaded, blend_mul, depth_draw_never, shadows_disabled;

void fragment() {
	vec2 p = UV * 2.0 - 1.0;
	float weight = max(0.0, 1.0 - dot(p, p));
	ALBEDO = vec3(1.0) - vec3(0.38, 0.34, 0.25) * weight * weight;
}
