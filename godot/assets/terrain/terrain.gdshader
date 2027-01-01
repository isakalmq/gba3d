// The terrain mesh (native/src/terrain.cpp): vertex colours from the styles' palettes, and
// each style's fine detail drawn here, per pixel, from the world position.
// UV.x is the style's shape (-1 ground, 0 creased, 1 strata, 2 rounded, 3 jagged, 4 smooth),
// UV.y its detail (the band count for strata, -2 on continuous rock surfaces); UV2.x the
// coverage of exposed stone, UV2.y the height within strata or the crevice depth. CUSTOM0 is the
// share of a ground that ends in a line there (TerrainMesh::crisp), zero elsewhere.
shader_type spatial;

varying vec3 world_pos;
varying vec3 world_normal;
varying vec4 attrs;
varying vec4 crisp;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	attrs = vec4(UV, UV2);
	crisp = CUSTOM0;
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

// Three dark beds between four light ones. The half-period and
// quarter-period offset leave a full light band at both ends.
float rock_layers(float height, float bands, vec3 normal) {
	float phase = height * (bands + 0.5) + 0.25;
	float distance_to_dark = abs(fract(phase + 0.5) - 0.5);
	float aa = clamp(0.5 * fwidth(phase), 0.015, 0.24);
	float width = 0.1925;
	float light_band = smoothstep(width - aa, width + aa, distance_to_dark);
	float facing = dot(normalize(normal), normalize(vec3(-0.65, 0.75, -0.3)));
	float highlight = smoothstep(0.45, 0.76, facing);
	return mix(0.79, 1.03, light_band) + 0.0425 + 0.10 * highlight;
}

// Use connected 3D coordinates so lichen wraps over ledges. Seepage runs
// vertically down the face, whereas moss collects on shelves and in cracks.
vec3 weathered_rock(vec3 stone, vec3 p, float up, float crack) {
	vec4 around = surroundings(environment_uv(world_pos));
	float streak = vnoise(p * vec3(3.2, 0.65, 3.2));
	float lichen_noise = vnoise(p * 1.7) * 0.65 + vnoise(p * 8.3) * 0.35;
	float shelter = max(around.r, around.b) * (1.0 - around.a);
	float damp = smoothstep(0.52, 1.06, max(around.b, around.a) + 0.32 * (streak - 0.5));
	float shelf = smoothstep(0.15, 0.76, up);
	float growth = lichen_noise + 0.48 * shelter + 0.16 * crack + 0.09 * shelf;
	float moss = smoothstep(0.91, 1.04, growth) * smoothstep(0.08, 0.53, shelter);
	stone *= 1.0 - damp * (0.19 - 0.08 * shelf);
	stone += (1.0 - shelter) * shelf * (1.0 - damp) * vec3(0.039, 0.029, 0.012);
	vec3 lichen = mix(vec3(0.66, 0.74, 0.40), vec3(0.39, 0.60, 0.32), smoothstep(0.96, 1.22, growth));
	return mix(stone, lichen * (0.72 + 0.38 * stone.g), 0.61 * moss);
}

void fragment() {
	vec3 p = world_pos + world_offset;
	float shape = attrs.x;
	float steep = 1.0 - clamp(world_normal.y, 0.0, 1.0);
	float rock = smoothstep(0.03, 0.18, steep);   // as terrain.cpp colours it
	vec3 base = COLOR.rgb;
	float k = 1.0;
	bool strata = shape > 0.5 && shape < 1.5;
	bool mapped = strata || attrs.y < -1.5;
	// Coverage describes the contact with the floor, the same for every rock
	// and independent of water. Only the pattern on the stone differs.
	float rock_coverage = mapped ? attrs.z : max(attrs.z, shape < 0.0 ? 0.0 : rock);
	// A crisp ground (sand or grass) stops at a slightly ragged line up the rock: the vertices carry its
	// share of their colour, so the two can be taken apart again. A mesh without any reads black.
	float pixel = max(length(dFdx(p)), length(dFdy(p)));
	float edge_width = max(fwidth(crisp.a), 0.02);
	if (crisp.a > 0.004 && crisp.r > 0.0) {
		float ragged = vnoise(p * 7.0) - 0.5;
		float at = crisp.a + 0.22 * ragged;
		vec3 tint = vec3(1.0);
		if (crisp.a < 1.0) {
			// Look toward the floor, since the wall itself can occupy a rock quarter.
			vec2 uv = ground_uv(world_pos) + world_normal.xz * 0.25 / ground_size;
			ivec2 size = textureSize(ground_colours, 0);
			ivec2 cell = clamp(ivec2(uv * vec2(size)), ivec2(0), size - 1);
			float lawn = texelFetch(coverage, cell, 0).r + turf_weight(texelFetch(ground_colours, cell, 0).a);
			if (lawn > 0.5) {
				edge_width = max(edge_width, min(pixel * 2.0, 0.14));
				float fade = smoothstep(0.0, 0.16, crisp.a);
				float spread = 0.78 * grass_fringe(p.xz, world_normal.xz, pixel, ragged);
				at += fade * spread;
				tint += fade * grass_tip(at - 0.5, spread, edge_width);
			}
		}
		float ground = smoothstep(0.5 - edge_width, 0.5 + edge_width, at);
		vec3 stone = (base - crisp.rgb) / max(1.0 - crisp.a, 0.05);
		base = mix(clamp(stone, 0.0, 1.0), crisp.rgb / crisp.a, ground) * tint;
		rock_coverage = clamp(rock_coverage + crisp.a - ground, 0.0, 1.0);
	}
	if (shape < 3.5 && rock_coverage > 0.0) {
		vec3 stone;
		if (strata) {
			stone = base * mix(1.0, rock_layers(attrs.w, attrs.y, world_normal), rock);
		} else {
			// Cool the sunlit stone slightly. The lawn can meet it at the
			// foot, where it must use its own colour under the grass detail.
			// Catch a narrow highlight along the sun-facing bevels.
			float facing = dot(normalize(world_normal), normalize(vec3(0.38, 0.81, 0.44)));
			float glint = smoothstep(0.89, 0.98, facing);
			stone = base * vec3(0.96, 0.967, 1.095) * stone_grain(p);
			stone += vec3(0.048, 0.045, 0.031) * glint;
			if (rock > 0.0) {
				float planes = rock_planes(p, world_normal) - 0.058 * attrs.w;
				stone *= mix(1.0, planes, 0.76 * rock);
			}
		}
		if (enhanced_shade) {
			float crack = strata ? 0.0 : clamp(attrs.w, 0.0, 1.0);
			stone = weathered_rock(stone, p, world_normal.y, crack);
		}
		// Solid stone normally skips ground detail. Only sample it along
		// a numbered edge where blades can reach onto the level rock.
		bool flat_edge = false;
		if (shape < 0.0 && rock_coverage >= 1.0) {
			float line = textureLod(ground_edges, ground_uv(world_pos), 0.0).a;
			flat_edge = line > 0.0 && line < 1.0;
		}
		if (rock_coverage < 1.0 || flat_edge) {
			// The mesh already blends the floor and cliff palettes. Apply
			// texture detail and normal perturbation with the same coverage.
			vec3 floor_normal = NORMAL;
			float lawn_cover, sand_cover;
			vec3 floor_rgb = ground_detail(base, world_pos, floor_normal, mat3(VIEW_MATRIX), lawn_cover, sand_cover);
			if (flat_edge) rock_coverage = 1.0 - lawn_cover;
			stone = mix(floor_rgb, stone, rock_coverage);
			NORMAL = normalize(mix(floor_normal, NORMAL, rock_coverage));
		}
		base = stone;
	} else if (shape < 3.5 || (steep < 0.03 && any(greaterThan(texture(coverage, ground_uv(world_pos)), vec4(0.0))))) {
		base = ground_detail(base, world_pos, NORMAL, mat3(VIEW_MATRIX));
	} else {
		// smooth: streaks falling down it (a waterfall)
		float s = fbm(vec3(p.x * 5.0, p.y * 1.2 + TIME * 2.0, p.z * 5.0));
		k = mix(1.0, 0.8 + 0.4 * s, rock);
	}
	// Vertex alpha is the fraction of daylight reaching the passage. Its end is the game's dark
	// grey, not black: a cave goes on in there.
	// A pixel on the edge of a triangle can lie outside it, where the share runs past its ends.
	daylight = clamp(COLOR.a, 0.0, 1.0);
	ALBEDO = to_linear(clamp(base * k, 0.0, 1.0) * daylight) * contact(world_pos);
	EMISSION = vec3(0.22, 0.17, 0.23) * (1.0 - daylight);
	ROUGHNESS = 1.0;
}
