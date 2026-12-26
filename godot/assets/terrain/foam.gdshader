// The foam where a waterfall lands: a model's material named `water_foam` (WorldLighting). Round
// lumps of white water that well up and sink again, laid out by where they are in the world so that
// they run on from tile to tile. UV.x is how high the foam stands at a point, 0 at its outer edge
// (tools/blender/overworld/waterfall.py).
shader_type spatial;

#include "res://assets/lighting/sun.gdshaderinc"

varying vec3 world;

float swell(vec2 p) {
	float t = TIME * 2.6;
	return 0.5 + 0.25 * sin(p.x * 7.3 + 1.7 * sin(p.y * 3.1) + t) + 0.25 * sin(p.x * 11.9 - p.y * 5.3 - 1.4 * t);
}

void vertex() {
	world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float lump = swell(world.xz);
	VERTEX.y += UV.x * 0.14 * (lump - 0.5);
	VERTEX.z += (1.0 - UV.x) * 0.10 * (swell(world.xx + 3.0) - 0.5);
}

void fragment() {
	float own = swell(world.xz);
	float aa = fwidth(own) + 0.03;
	vec3 foam = mix(vec3(0.46, 0.60, 0.72), vec3(0.70, 0.78, 0.82), smoothstep(0.42 - aa, 0.42 + aa, own + 0.25 * UV.x));
	ALBEDO = foam;
	ROUGHNESS = 1.0;
	NORMAL = normalize(mat3(VIEW_MATRIX) * vec3(0.0, 1.0, 0.3));
}
