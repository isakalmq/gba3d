// The terrain mesh (native/src/terrain.cpp): vertex colours from the styles' palettes, and
// each style's fine detail drawn here, per pixel, from the world position.
// UV.x is the style's shape (-1 ground, 0 creased, 1 strata, 2 rounded, 3 jagged, 4 smooth),
// UV.y its detail (-2 on mapped faces, -1 on a stone bank, rib projection for strata); UV2.x the band count for strata or exposed stone
// coverage otherwise, UV2.y the height within strata or the crevice depth.
shader_type spatial;

varying vec3 world_pos;
varying vec3 world_normal;
varying vec4 attrs;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	attrs = vec4(UV, UV2);
}

#include "res://assets/terrain/ground.gdshaderinc"
varying float daylight;
#define TERRAIN_DAYLIGHT
#include "res://assets/lighting/sun.gdshaderinc"

// Broken seams in the stone follow one oblique grain across the floor,
// boulders and vertical faces. A finer layer picks out scattered chips.
float stone_grain(vec3 p) {
	vec3 q = vec3(p.x + 0.62 * p.z, p.y, p.z - 0.62 * p.x);
	float bed = vnoise(q * vec3(1.1, 1.6, 1.8));
	float grain = vnoise(q * vec3(3.2, 4.1, 6.5));
	float chip = vnoise(q * 9.0);
	float seam = 0.52 * bed + 0.36 * grain + 0.12 * chip;
	float shade = 1.0 - smoothstep(0.34, 0.41, seam);
	float fleck = smoothstep(0.66, 0.77, grain * 0.65 + chip * 0.35);
	return 1.0 + 0.039 * (bed - 0.5) - 0.032 * shade + 0.036 * fleck + 0.026 * (chip - 0.5);
}

float rock_planes(vec3 p, vec3 normal) {
	// Broad planes of sunlit stone.
	float facing = dot(normalize(normal), normalize(vec3(-0.6, 0.8, -0.35)));
	float facet = floor(3.0 * facing + 0.5) / 3.0;
	// Broken bands carry the facets across level walkable summits.
	vec3 stone = vec3(p.x + p.z * 0.52, p.y * 0.63, p.z - p.x * 0.46);
	float vein = vnoise(stone * 1.15) + 0.35 * vnoise(stone * 2.3);
	float plane = smoothstep(0.47, 0.53, vein) + smoothstep(0.78, 0.84, vein);
	return 0.87 + 0.085 * facet + 0.078 * plane;
}

void fragment() {
	vec3 p = world_pos + world_offset;
	float shape = attrs.x;
	float steep = 1.0 - clamp(world_normal.y, 0.0, 1.0);
	float rock = smoothstep(0.03, 0.18, steep);   // as terrain.cpp colours it
	vec3 base = COLOR.rgb;
	float k = 1.0;
	bool strata = shape > 0.5 && shape < 1.5;
	bool mapped = attrs.y < -1.5;
	bool bank = attrs.y < 0.0 && !mapped;
	if (!strata && (attrs.z > 0.0 || mapped || bank)) {
		// Cool the sunlit stone slightly. The lawn can meet it at the
		// foot, where it must use its own colour under the grass detail.
		// Catch a narrow highlight along the sun-facing bevels.
		float facing = dot(normalize(world_normal), normalize(vec3(0.38, 0.81, 0.44)));
		float glint = smoothstep(0.89, 0.98, facing);
		vec3 stone = base * vec3(0.96, 0.967, 1.095) * stone_grain(p);
		stone += vec3(0.048, 0.045, 0.031) * glint;
		if (rock > 0.0) {
			float planes = rock_planes(p, world_normal) - 0.058 * attrs.w;
			stone *= mix(1.0, planes, 0.76 * rock);
		}
		if (mapped && attrs.z < 1.0) {
			// The mesh already blends the floor and cliff palettes. Apply
			// texture detail and normal perturbation with the same coverage.
			vec3 floor_normal = NORMAL;
			vec3 floor_rgb = ground_detail(base, world_pos, floor_normal, mat3(VIEW_MATRIX));
			stone = mix(floor_rgb, stone, attrs.z);
			NORMAL = normalize(mix(floor_normal, NORMAL, attrs.z));
		}
		base = stone;
		if (bank) {
			// A broken, pixel-wide edge follows the crevices at the foot.
			float edge = attrs.z - 0.35 - 0.25 * attrs.w + 0.44 * (vnoise(p * 4.5) - 0.5);
			float aa = clamp(0.5 * fwidth(edge), 0.001, 0.14);
			float cover = smoothstep(-aa, aa, edge);
			vec3 lawn_normal = VIEW_MATRIX[1].xyz;
			vec3 lawn = ground_detail(texture(ground_colours, ground_uv(world_pos)).rgb, world_pos, lawn_normal, mat3(VIEW_MATRIX));
			// A short contact shadow anchors the cliff without tinting the grass.
			base = mix(lawn, stone, cover) * (1.0 - 0.14 * (1.0 - smoothstep(0.0, 0.4, abs(edge))));
			NORMAL = normalize(mix(lawn_normal, NORMAL, cover));
		}
	} else if (shape < -0.5 || (steep < 0.03 && any(greaterThan(texture(coverage, ground_uv(world_pos)).rg, vec2(0.0))))) {
		base = ground_detail(base, world_pos, NORMAL, mat3(VIEW_MATRIX));
	} else if (strata) {
		// Three dark beds between four light ones. The half-period and
		// quarter-period offset leave a full light band at both ends.
		float phase = attrs.w * (attrs.z + 0.5) + 0.25;
		float distance_to_dark = abs(fract(phase + 0.5) - 0.5);
		float aa = clamp(0.5 * fwidth(phase), 0.015, 0.24);
		float width = 0.1925;
		float light_band = smoothstep(width - aa, width + aa, distance_to_dark);
		float facing = dot(normalize(world_normal), normalize(vec3(-0.65, 0.75, -0.3)));
		float highlight = smoothstep(0.45, 0.76, facing);
		float stone = mix(0.79, 1.03, light_band);
		k = mix(1.0, stone + 0.0425 + 0.10 * highlight, rock);
		base *= vec3(0.98, 1.25, 1.35);
	} else if (shape < 3.5) {
		k = rock_planes(p, world_normal);
		if (shape > 1.5 && shape < 2.5) {
			k = mix(1.0, k, 0.65);
		} else if (shape > 2.5) {
			k *= 1.0 - 0.09 * attrs.w * rock;
		}
	} else {
		// smooth: streaks falling down it (a waterfall)
		float s = fbm(vec3(p.x * 5.0, p.y * 1.2 + TIME * 2.0, p.z * 5.0));
		k = mix(1.0, 0.8 + 0.4 * s, rock);
	}
	// Vertex alpha is the fraction of daylight reaching the passage.
	daylight = COLOR.a;
	ALBEDO = to_linear(clamp(base * k, 0.0, 1.0) * daylight) * contact(world_pos);
	EMISSION = to_linear(vec3(0.055, 0.040, 0.095)) * (1.0 - daylight);
	ROUGHNESS = 1.0;
}
