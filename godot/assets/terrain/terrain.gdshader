// The terrain mesh (native/src/terrain.cpp): vertex colours from the styles' palettes, and
// each style's fine detail drawn here, per pixel, from the world position.
// UV.x is the style's shape (-1 ground, 0 creased, 1 strata, 2 rounded, 3 jagged, 4 smooth),
// UV.y its detail; UV2.x its bands, UV2.y the layer offset for strata or crevice depth otherwise.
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
#include "res://assets/lighting/sun.gdshaderinc"

void fragment() {
	vec3 p = world_pos + world_offset;
	float shape = attrs.x;
	float steep = 1.0 - clamp(world_normal.y, 0.0, 1.0);
	float rock = smoothstep(0.03, 0.18, steep);   // as terrain.cpp colours it
	vec3 base = COLOR.rgb;
	float k = 1.0;
	if (shape < -0.5 || (steep < 0.03 && texture(coverage, ground_uv(world_pos)).r > 0.0)) {
		base = ground_detail(base, world_pos, NORMAL, mat3(VIEW_MATRIX));
	} else if (shape < 3.5) {
		// Broad planes of sunlit stone.
		float facing = dot(normalize(world_normal), normalize(vec3(-0.6, 0.8, -0.35)));
		float facet = floor(3.0 * facing + 0.5) / 3.0;
		// Broken bands carry the facets across level walkable summits.
		vec3 stone = vec3(p.x + p.z * 0.52, p.y * 0.63, p.z - p.x * 0.46);
		float vein = vnoise(stone * 1.15) + 0.35 * vnoise(stone * 2.3);
		float plane = smoothstep(0.47, 0.53, vein) + smoothstep(0.78, 0.84, vein);
		k = 0.87 + 0.085 * facet + 0.078 * plane;
		// Follow the relief sculpted by the mesh. The seam of each layer
		// and the volcanic clefts stay in register with the actual slopes.
		if (shape > 0.5 && shape < 1.5) {
			// Each layer breaks into short, offset slabs. The staggered
			// cracks die out at the joints instead of running up the wall.
			float height = p.y * attrs.z;
			float nick = vnoise(vec3(p.x * attrs.y, height, p.z * attrs.y));
			float phase = height + 0.7 * attrs.w + 0.12 * (smoothstep(0.44, 0.53, nick) - 0.5);
			float aa = clamp(fwidth(phase), 0.015, 0.22);
			float row = floor(phase);
			float layer = fract(phase);
			float stagger = hash(vec3(row, 2.0, 3.0));
			vec2 along = p.xz * attrs.y * (0.55 + 0.29 * stagger) + stagger;
			along += 0.65 * nick + (stagger - 0.5) * 0.7 * (layer - 0.5);
			vec2 slab = floor(along);
			float chip = hash(vec3(slab, row));
			float joint = 1.0 - smoothstep(0.035, 0.09 + aa, min(layer, 1.0 - layer));
			float ledge = 1.0 - smoothstep(0.045, 0.13 + aa, abs(layer - (0.66 + 0.21 * chip)));
			vec2 edge = abs(fract(along) - 0.5);
			vec2 split = smoothstep(vec2(0.32), vec2(0.49), edge);
			vec2 tangent = abs(world_normal.zx);
			float crack = dot(split, tangent) / max(0.01, tangent.x + tangent.y);
			float face = 0.95 + 0.16 * chip + 0.16 * ledge - 0.31 * crack * smoothstep(0.12, 0.61, nick);
			k = mix(k, mix(face, 0.70 + 0.19 * nick, joint), rock);
			base = mix(base, base * vec3(0.98, 1.25, 1.35), rock);
		} else if (shape > 1.5 && shape < 2.5) {
			k = mix(1.0, k, 0.65);
		} else if (shape > 2.5) {
			k *= 1.0 - 0.09 * attrs.w * rock;
		}
	} else {
		// smooth: streaks falling down it (a waterfall)
		float s = fbm(vec3(p.x * 5.0, p.y * 1.2 + TIME * 2.0, p.z * 5.0));
		k = mix(1.0, 0.8 + 0.4 * s, rock);
	}
	ALBEDO = to_linear(clamp(base * k, 0.0, 1.0)) * contact(world_pos);
	ROUGHNESS = 1.0;
}
