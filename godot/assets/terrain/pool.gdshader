// Water in a basin that a fountain falls into: a model's material named `water_pool`
// (WorldLighting). UV is the place on the surface from the middle, 1 being the ring where the
// water lands (tools/blender/overworld/rustboro_fountain.py). Ripples run out from there.
shader_type spatial;

#include "res://assets/lighting/sun.gdshaderinc"

const int DROPS = 9;

float hash(float n) {
	return fract(sin(n * 12.9898) * 43758.5453);
}

float vnoise(vec2 p) {
	vec2 i = floor(p), f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	vec4 h = fract(sin(vec4(0.0, 1.0, 57.0, 58.0) + i.x + i.y * 57.0) * 43758.5453);
	return mix(mix(h.x, h.y, f.x), mix(h.z, h.w, f.x), f.y);
}

// The height of the water: rings from the landing, bent so they aren't true circles, and
// rounder ones where single drops hit it.
float height(vec2 p) {
	float r = length(p) + 0.09 * (vnoise(p * 3.1 + TIME * 0.25) - 0.5);
	float out_from = abs(r - 1.0);
	float h = sin(out_from * 27.0 - TIME * 6.0) * exp(-out_from * 3.4);
	h += 0.35 * (vnoise(p * 5.0 + vec2(TIME * 0.7, -TIME * 0.5)) - 0.5);
	for (int i = 0; i < DROPS; i++) {
		float n = float(i);
		float beat = TIME * 0.62 + n / float(DROPS);
		float age = fract(beat);
		float seed = n * 7.3 + mod(floor(beat), 97.0) * 3.1;
		float a = 6.2832 * hash(seed);
		vec2 at = (0.95 + 0.4 * hash(seed + 1.7)) * vec2(cos(a), sin(a));
		float d = distance(p, at) - 0.5 * age;
		h += 0.8 * (1.0 - age) * smoothstep(0.0, 0.1, age) * sin(d * 40.0) * exp(-d * d * 260.0);
	}
	return h;
}

void fragment() {
	vec2 p = UV;
	float r = length(p);
	const float STEP = 0.012;
	float h = height(p);
	vec2 slope = vec2(height(p + vec2(STEP, 0.0)) - h, height(p + vec2(0.0, STEP)) - h) / STEP;
	// the light side and the dark side of each ripple
	float lit = dot(slope, vec2(-0.42, -0.9)) * 0.055;
	vec3 deep = vec3(0.315, 0.49, 0.505), shallow = vec3(0.44, 0.61, 0.61);
	vec3 water = mix(shallow, deep, smoothstep(0.75, 1.5, r));
	water += vec3(0.095, 0.105, 0.10) * clamp(lit, -1.0, 1.0);
	water = mix(water, vec3(0.80, 0.93, 0.93), 0.55 * smoothstep(0.62, 1.2, lit));
	// broken foam where the water lands
	float churn = vnoise(p * 13.0 + vec2(0.0, TIME * 2.3)) + 0.6 * vnoise(p * 25.0 - TIME * 3.1);
	float foam = (1.0 - smoothstep(0.02, 0.17, abs(r - 1.01))) * smoothstep(0.45, 1.05, churn + 0.12);
	ALBEDO = mix(water, vec3(0.88, 0.96, 0.96), foam * 0.85);
	NORMAL = normalize(NORMAL + mat3(VIEW_MATRIX) * vec3(-slope.x, 0.0, -slope.y) * 0.006);
	ROUGHNESS = 1.0;
}
