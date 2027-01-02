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
varying float obstruction;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	attrs = vec4(UV, UV2);
	crisp = CUSTOM0;
	obstruction = CUSTOM1.x;
}

#include "res://assets/terrain/ground.gdshaderinc"
varying float daylight;
#define TERRAIN_DAYLIGHT
#include "res://assets/lighting/sun.gdshaderinc"

// Nearest and next nearest stone centres in a skewed bed. A thin seam
// dies out along each joint and catches light on just one side.
vec3 bedrock(vec2 p, float pixel) {
	vec2 cell = floor(p);
	vec2 local = fract(p);
	float first = 8.0, second = 8.0, tint = 0.0, side = 0.0;
	for (int z = -1; z <= 1; z++) {
		for (int x = -1; x <= 1; x++) {
			vec2 tile = vec2(float(x), float(z));
			vec2 centre = vec2(hash(vec3(cell + tile, 3.7)), hash(vec3(cell + tile, 6.1)));
			vec2 r = tile + 0.17 + 0.66 * centre - local;
			float d = dot(r, r);
			second = min(second, max(first, d));
			if (d < first) {
				first = d;
				tint = centre.x;
				side = dot(r, vec2(0.65, 0.76));
			}
		}
	}
	float gap = second - first;
	float edge = 1.0 - smoothstep(0.0, 0.035 + pixel, gap);
	float bevel = 1.0 - smoothstep(0.0, 0.11 + pixel, gap);
	return vec3(tint - 0.5, edge, bevel * side);
}

// Project the stone in world space so the grain turns over a lip
// without stretching down the wall or restarting at a map boundary.
vec3 stone_surface(vec3 p, vec3 n, float pixel, float steep) {
	vec3 q = vec3(p.x + 0.38 * p.z, p.y + 0.13 * p.x, p.z - 0.38 * p.x);
	float bed = vnoise(q * vec3(0.76, 1.38, 0.76));
	float flake = vnoise(q * 5.2);
	q += vec3(0.052 * (flake - 0.5) + 0.31 * (bed - 0.5));
	vec3 weight = pow(abs(n), vec3(4.0));
	weight /= max(0.001, dot(weight, vec3(1.0)));
	vec3 slab = bedrock(q.zy * vec2(0.85, 1.42), pixel) * weight.x
	          + bedrock(q.xz * vec2(0.59, 0.87), pixel) * weight.y
	          + bedrock(q.xy * vec2(0.87, 1.42), pixel) * weight.z;
	float broken = smoothstep(0.50, 0.77, bed * 0.62 + flake * 0.38);
	float grain = smoothstep(0.70, 0.79, flake) - smoothstep(0.72, 0.83, 1.0 - flake);
	float joint = (0.11 * slab.z - 0.112 * slab.y) * broken * (1.0 - smoothstep(0.05, 0.15, pixel));
	float plane = 0.045 * slab.x + 0.032 * (smoothstep(0.43, 0.53, bed) - 0.5);
	return vec3(plane + joint + 0.027 * grain) * (0.67 + 0.33 * steep);
}

// Vary the width of the beds without losing the light top and bottom
// ledges or carrying a stripe across a walkable plateau.
float rock_layers(float height, float bands, vec3 p, float pixel) {
	float drift = vnoise(vec3(p.xz * 0.92, p.y * 1.3));
	float phase = height * (bands + 0.5) + 0.25 + 0.24 * (drift - 0.5);
	float across = fract(phase + 0.5) - 0.5;
	float aa = clamp(0.5 * pixel * (bands + 0.5), 0.022, 0.22);
	float width = 0.076 + 0.10 * drift;
	float shadow = 1.0 - smoothstep(width - aa, width + aa, abs(across));
	float lip = 1.0 - smoothstep(0.0, 0.105 + aa, abs(across - width - 0.065));
	return 1.045 - 0.16 * shadow + 0.082 * lip;
}

// Seepage streaks down the face while exposed shelves catch more light.
vec3 weathered_rock(vec3 stone, vec3 p, float up) {
	vec4 around = surroundings(environment_uv(world_pos));
	float streak = vnoise(p * vec3(3.2, 0.65, 3.2));
	float shelter = max(around.r, around.b) * (1.0 - around.a);
	float damp = smoothstep(0.52, 1.06, max(around.b, around.a) + 0.32 * (streak - 0.5));
	float shelf = smoothstep(0.15, 0.76, up);
	stone *= 1.0 - damp * (0.19 - 0.08 * shelf);
	return stone + (1.0 - shelter) * shelf * (1.0 - damp) * vec3(0.039, 0.029, 0.012);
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
	vec3 face = normalize(cross(dFdy(p), dFdx(p)));
	if (dot(face, world_normal) < 0.0) face = -face;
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
			vec4 look = texelFetch(coverage, cell, 0);
			float pattern = texelFetch(ground_colours, cell, 0).a;
			float lawn = look.r + turf_weight(pattern);
			// Windblown sand lodges in the low joints, leaving the high planes bare.
			float sand = surface_weights(pattern, look.g).y;
			float pocket = smoothstep(0.28, 0.86, attrs.w + 0.35 * ragged);
			at += sand * smoothstep(0.0, 0.28, crisp.a) * (0.19 * pocket + 0.12 * ragged);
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
		vec3 n = normalize(mix(world_normal, face, 0.31 * rock));
		NORMAL = normalize(mat3(VIEW_MATRIX) * n);
		vec3 relief = stone_surface(p, n, pixel, rock);
		float facing = dot(n, normalize(vec3(-0.56, 0.78, 0.32)));
		float plane = floor(facing * 4.0 + 0.5) * 0.25;
		vec3 stone = base + relief;
		if (strata) {
			stone *= mix(1.0, rock_layers(attrs.w, attrs.y, p, pixel), rock);
		} else {
			stone *= vec3(0.970, 0.982, 1.080);
			stone += rock * (plane * 0.065 - 0.032 * attrs.w);
			stone += smoothstep(0.79, 0.95, facing) * rock * vec3(0.028, 0.024, 0.013);
			stone += (1.0 - max(facing, 0.0)) * rock * vec3(-0.014, -0.003, 0.021);
		}
		if (enhanced_shade) {
			stone = weathered_rock(stone, p, world_normal.y);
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
	// Less direct sky reaches a recess. Leave a cool bounce in the shade.
	ALBEDO *= 1.0 - min(0.68, obstruction) * vec3(0.83, 0.74, 0.60);
	EMISSION = vec3(0.22, 0.17, 0.23) * (1.0 - daylight);
	ROUGHNESS = 1.0;
}
