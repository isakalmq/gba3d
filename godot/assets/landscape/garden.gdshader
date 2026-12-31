shader_type spatial;
render_mode cull_disabled;
#include "res://assets/lighting/sun.gdshaderinc"

// UV.x is flexibility, zero on wood, stone and the roots of blades.
void vertex() {
	if (UV.y > 0.0) {
		float age = fract(TIME * 0.16 + UV.y * 0.618);
		float phase = age * 12.566 + UV.y;
		VERTEX += vec3(1.7 * age + 0.36 * cos(phase), 2.45 - 3.3 * age, 0.51 * sin(phase));
	}
	float breeze = sin(dot(VERTEX.xz, vec2(1.7, 0.8)) - TIME * 1.65);
	float flutter = sin(VERTEX.z * 6.0 + TIME * 3.2);
	VERTEX.x += UV.x * (0.03 * breeze + 0.009 * flutter);
}

void fragment() {
	if (!FRONT_FACING) NORMAL = -NORMAL;
	ALBEDO = pow(COLOR.rgb, vec3(1.58));
	ROUGHNESS = 0.9;
}
