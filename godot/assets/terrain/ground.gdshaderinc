// What the terrain (terrain.gdshader) and models standing in the ground (ground.gdshader:
// a ledge's grass) share, so their ground looks the same: noise, the ground's mottle, and
// the colours' conversion (the colours are sRGB, as the GBA shows them).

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

// the ground's faint mottle, a factor on its colour at world position p
float ground_mottle(vec3 p) {
	return 0.93 + 0.14 * fbm(vec3(p.x * 2.5, 0.0, p.z * 2.5));
}
// one texel per quarter tile, sRGB; texel (0, 0) is the quarter at ground_origin
uniform sampler2D ground_colours : filter_linear, repeat_disable;
uniform vec2 ground_origin;   // world X and Z of the region's north-west corner
uniform vec2 ground_size;     // the region's size, in tiles
uniform sampler2D meadow : filter_linear_mipmap, repeat_disable;

uniform sampler2D coverage : filter_linear, repeat_disable;

vec2 ground_uv(vec3 p) {
	return (p.xz - ground_origin) / ground_size;
}

// The atlas holds grass and sand side by side. Keep a gutter for mip filtering.
vec3 ground_detail(vec3 base, vec3 p) {
	vec2 weights = texture(coverage, ground_uv(p)).rg;
	vec2 uv = abs(fract((p.xz + vec2(1.7, 3.2)) / 12.0) * 2.0 - 1.0);
	uv = (uv * 0.94 + 0.03) * vec2(0.5, 1.0);
	vec3 leaf = texture(meadow, uv).rgb;
	vec3 sand = texture(meadow, uv + vec2(0.5, 0.0)).rgb;
	float blades = dot(leaf - vec3(0.61, 0.82, 0.28), vec3(0.78, 0.52, 0.32));
	vec3 grass_detail = vec3(blades * 0.30) + vec3(0.13, 0.02, 0.125);
	vec3 sand_detail = (sand - vec3(0.97, 0.78, 0.46)) * 0.65;
	return base * ground_mottle(p) + weights.r * grass_detail + weights.g * sand_detail;
}
