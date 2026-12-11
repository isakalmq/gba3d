// The terrain mesh (native/src/terrain.cpp): vertex colours from the styles' palettes, and
// each style's fine detail drawn here, per pixel, from the world position (no textures).
// UV.x is the style's shape (-1 ground, 0 creased, 1 strata, 2 rounded, 3 jagged, 4 smooth),
// UV.y its detail; UV2.x its bands, UV2.y how deep in a crevice the vertex is.
shader_type spatial;
render_mode diffuse_lambert, specular_disabled;

varying vec3 world_pos;
varying vec3 world_normal;
varying vec4 attrs;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	attrs = vec4(UV, UV2);
}

float hash(vec3 p) {
	p = fract(p * 0.3183099 + vec3(0.71, 0.113, 0.419));
	p *= 17.0;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

float vnoise(vec3 x) {
	vec3 i = floor(x);
	vec3 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
	           mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x), mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y),
	           f.z);
}

// 0..1
float fbm(vec3 p) {
	return (0.5 * vnoise(p) + 0.25 * vnoise(p * 2.03 + 7.1) + 0.125 * vnoise(p * 4.07 + 3.3)) / 0.875;
}

vec3 to_linear(vec3 c) {
	return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c));
}

void fragment() {
	vec3 p = world_pos;
	float shape = attrs.x;
	float detail = max(attrs.y, 0.5);
	float bands = attrs.z > 0.0 ? attrs.z : 3.0;
	float steep = 1.0 - clamp(world_normal.y, 0.0, 1.0);
	float rock = smoothstep(0.03, 0.18, steep);   // as terrain.cpp colours it
	float k = 1.0;
	if (shape < -0.5) {
		// ground: a faint mottle
		k = 0.93 + 0.14 * fbm(vec3(p.x * 2.5, 0.0, p.z * 2.5));
	} else if (shape < 0.5) {
		// creased: crevices running down the rock, thin and dark, with grain between
		float s = fbm(vec3(p.x * detail * 2.5, p.y * detail * 0.35, p.z * detail * 2.5));
		float line = 1.0 - smoothstep(0.0, 0.06, abs(s - 0.5));
		float grain = fbm(p * 9.0);
		k = mix(0.95 + 0.1 * grain, (0.88 + 0.25 * s) * (1.0 - 0.35 * line) * (0.92 + 0.16 * grain), rock);
	} else if (shape < 1.5) {
		// strata: a groove at the foot of each band, the band lighter toward its top
		float y = p.y * bands + 0.3 * fbm(vec3(p.x * 1.2, 0.0, p.z * 1.2));
		float f = fract(y);
		float groove = 1.0 - smoothstep(0.0, 0.14, f);
		float grain = fbm(vec3(p.x * 5.0, p.y * 18.0, p.z * 5.0));
		k = mix(0.95 + 0.1 * grain, (0.8 + 0.3 * f) * (1.0 - 0.5 * groove) * (0.9 + 0.2 * grain), rock);
	} else if (shape < 2.5) {
		// rounded: soft blotches, on the tops too
		float s = fbm(p * detail * 1.2);
		k = mix(0.92 + 0.16 * s, 0.82 + 0.3 * s, rock);
	} else if (shape < 3.5) {
		// jagged: sharp, deep crevices
		float s = fbm(vec3(p.x * detail * 2.0, p.y * detail * 0.45, p.z * detail * 2.0));
		float line = 1.0 - smoothstep(0.0, 0.09, abs(s - 0.5));
		float grain = fbm(p * 11.0);
		k = mix(0.95 + 0.1 * grain, (0.9 + 0.2 * s) * (1.0 - 0.45 * line) * (0.9 + 0.2 * grain), rock);
	} else {
		// smooth: streaks falling down it (a waterfall)
		float s = fbm(vec3(p.x * 5.0, p.y * 1.2 + TIME * 2.0, p.z * 5.0));
		k = mix(1.0, 0.8 + 0.4 * s, rock);
	}
	ALBEDO = to_linear(clamp(COLOR.rgb * k, 0.0, 1.0));
	ROUGHNESS = 1.0;
}
