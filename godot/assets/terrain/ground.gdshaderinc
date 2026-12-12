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
	return 0.965 + 0.07 * vnoise(vec3(p.x * 1.8, 0.0, p.z * 1.8));
}
// one texel per quarter tile, sRGB; texel (0, 0) is the quarter at ground_origin
uniform sampler2D ground_colours : filter_linear, repeat_disable;
uniform vec3 world_offset; // map origin in the connected world
uniform vec2 ground_origin;   // world X and Z of the region's north-west corner
uniform vec2 ground_size;     // the region's size, in tiles
uniform sampler2D meadow : filter_linear_mipmap, repeat_disable;

uniform sampler2D contact_shade : hint_default_black, filter_linear, repeat_disable;
uniform sampler2D coverage : filter_linear, repeat_disable;

vec2 ground_uv(vec3 p) {
	return (p.xz - ground_origin) / ground_size;
}

// Shade the ground at the footprint, with a little cool skylight left in it.
vec3 contact(vec3 p) {
	return vec3(1.0) - texture(contact_shade, ground_uv(p)).r * vec3(0.46, 0.40, 0.30);
}

// The atlas holds grass and sand side by side. Keep a gutter for mip filtering.
vec2 meadow_uv(vec2 point) {
	vec2 uv = abs(fract((point + vec2(1.7, 3.2)) / 12.0) * 2.0 - 1.0);
	return (uv * 0.94 + 0.03) * vec2(0.5, 1.0);
}

uniform float grass_normal_strength : hint_range(0.0, 2.0, 0.05) = 0.55;

// Derive a smooth normal from the painted grass. Sample in world space so
// the gradient follows the mirrored atlas, even on meshes without tangents.
float grass_height(vec2 point) {
	return dot(texture(meadow, meadow_uv(point), 1.5).rgb, vec3(0.55, 0.35, 0.10));
}

vec3 ground_detail(vec3 base, vec3 p, inout vec3 normal, mat3 view_rotation) {
	vec2 weights = texture(coverage, ground_uv(p)).rg;
	// Coverage belongs to this map. Keep the pattern fixed across map transitions.
	p += world_offset;
	vec2 uv = meadow_uv(p.xz);
	vec2 dx = vec2(0.045, 0.0);
	vec2 slope = vec2(grass_height(p.xz - dx) - grass_height(p.xz + dx),
	                  grass_height(p.xz - dx.yx) - grass_height(p.xz + dx.yx));
	// Mint paths carry 155/255 grass coverage. Leave them almost flat.
	float amount = grass_normal_strength * pow(weights.r, 4.0);
	normal = normalize(normal + view_rotation * vec3(slope.x, 0.0, slope.y) * amount);
	vec3 leaf = texture(meadow, uv, 0.65).rgb;
	vec3 sand = texture(meadow, uv + vec2(0.5, 0.0), 0.65).rgb;
	float blades = dot(leaf - vec3(0.61, 0.82, 0.28), vec3(0.78, 0.52, 0.32));
	vec3 grass_detail = vec3(blades * 0.16) + vec3(0.13, 0.02, 0.125);
	vec3 sand_detail = (sand - vec3(0.97, 0.78, 0.46)) * 0.32;
	return base * ground_mottle(p) + weights.r * grass_detail + weights.g * sand_detail;
}
