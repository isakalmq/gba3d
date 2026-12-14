shader_type spatial;

#include "res://assets/terrain/ground.gdshaderinc"
#include "res://assets/lighting/sun.gdshaderinc"

uniform sampler2D shore : filter_linear, repeat_disable;
uniform sampler2D water_styles : filter_linear, repeat_disable;
uniform float reach;
uniform float samples_per_tile;
uniform float grid_offset;
varying vec3 local_pos;
varying vec2 shore_uv;
varying vec2 pos;
varying float top;

void vertex() {
	local_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec2 tile = local_pos.xz;
	shore_uv = ((tile + grid_offset) * samples_per_tile + 0.5) / vec2(textureSize(shore, 0));
	pos = tile + world_offset.xz;
	top = max(NORMAL.y, 0.0);
}

float seed(vec2 cell) {
	vec3 v = fract(cell.xyx * vec3(0.1031, 0.1030, 0.0973));
	v += dot(v, v.yzx + 33.33);
	return fract((v.x + v.y) * v.z);
}

// Small tapered crests with independent drift and fade on each row.
float crest(vec2 p, float t) {
	p.x += floor(p.y) * 0.47;
	float r = seed(floor(p));
	vec2 q = fract(p) - 0.5;
	float phase = t + r * 31.0;
	q.x += 0.11 * sin(phase) + 0.12 * cos(r * 123.0);
	q.y += 0.28 * sin(r * 83.0) - 0.10 * cos(phase) - 0.85 * q.x * q.x;
	float fade = smoothstep(0.15, 0.95, sin(phase + 1.1));
	return fade * (1.0 - smoothstep(0.48, 1.0, length(q * vec2(3.2 + 3.8 * r, 13.0))));
}

float glint(vec2 p, float t) {
	vec2 cell = floor(p);
	float r = seed(cell);
	vec2 q = abs(fract(p) - 0.22 - 0.56 * vec2(r, seed(cell + 17.0)));
	float pulse = smoothstep(0.948, 1.0, sin(t * 1.8 + r * 57.0));
	float star = sqrt(q.x) + sqrt(q.y * 0.77);
	return pulse * (1.0 - smoothstep(0.15, 0.30, star));
}

// A continuous cut through the turf. Shallow variations in the exposed
// soil stay fixed while the pond moves. Wet earth darkens at the waterline.
vec3 pond_bank(vec3 surface, float edge, float aa, float amount) {
	float cut = vnoise(vec3(pos * 3.2, 1.7));
	float grain = vnoise(vec3(pos * 8.5, 2.4));
	float width = 0.175 + 0.07 * cut + 0.024 * (grain - 0.5);
	float face = edge / width;
	float streak = 0.18 * (cut - 0.5) + 0.09 * (grain - 0.5);
	vec3 soil = mix(vec3(0.475, 0.319, 0.242), vec3(0.269, 0.163, 0.146),
	                smoothstep(0.08, 0.95, face + streak));
	soil *= 0.82 + 0.18 * smoothstep(0.0, 0.20, face) + streak;
	// Keep a band of cool shadow just beyond the foot of the bank.
	float shadow = 1.0 - smoothstep(0.105, 0.225, edge - width);
	vec3 shaded = mix(surface, vec3(0.128, 0.247, 0.415), shadow * 0.88);
	vec3 bank = mix(soil, shaded, smoothstep(width - aa, width + aa, edge));
	return mix(surface, bank, amount);
}

void fragment() {
	vec2 bank_distances = texture(shore, shore_uv).rg * reach;
	float d = bank_distances.r;
	vec2 uv_style = (local_pos.xz + grid_offset) / vec2(textureSize(water_styles, 0));
	vec3 style = texture(water_styles, uv_style).rgb;
	vec2 weights = style.rg / max(style.b, 0.001);
	float pond = weights.r;
	float sea = weights.g;
	// Mix independent phases rather than varying time across a transition.
	float small_wave = sin(3.3 * pos.x + sin(pos.y * 4.7) + TIME * 1.4)
	                 + sin(5.5 * pos.y - 1.7 * pos.x - TIME * 1.1);
	float swell = sin(4.2 * pos.y + 0.85 * pos.x + sin(2.2 * pos.x + TIME * 0.55) - TIME * 1.75);
	float still = sin(2.5 * pos.y + sin(pos.x * 2.2) + TIME * 0.32);
	float wave = mix(small_wave + sea * swell, still * 0.22, pond);
	float depth = max(0.0, bank_distances.g + wave * 0.055);
	vec3 water = mix(vec3(0.245, 0.603, 0.55), vec3(0.133, 0.455, 0.625), smoothstep(0.0, 1.35, depth));
	water = mix(water, vec3(0.122, 0.30, 0.587), smoothstep(0.85, reach, depth));
	vec3 pool = mix(vec3(0.264, 0.522, 0.664), vec3(0.207, 0.455, 0.64), smoothstep(0.0, 2.45, depth));
	water = mix(water, pool, pond) + vec3(0.009, 0.013, 0.009) * wave;
	float ripple = crest(pos * vec2(0.84, 2.12), TIME * 1.25);
	ripple += sea * 0.42 * smoothstep(0.88, 1.0, swell) * smoothstep(-0.2, 1.5, small_wave);
	ripple = mix(ripple, 0.31 * crest(pos * vec2(0.63, 1.35), TIME * 0.42), pond);
	float shine = mix(glint(pos * 0.83, TIME), 0.24 * glint(pos * 0.53, TIME * 0.34), pond) * smoothstep(0.3, 0.7, d);
	// Sample the first land quarter across the bank. Pond rims follow both
	// sand and grass, so changing ground material never steps the bank sideways.
	float aa = max(fwidth(d), 0.008);
	float cover = 0.0;
	vec3 land = vec3(0.0);
	if (d < 0.43 + 0.25 * pond && ground_size.x > 0.0 && top > 0.5) {
		vec2 step_uv = vec2(1.0) / vec2(textureSize(shore, 0));
		vec2 slope = vec2(texture(shore, shore_uv + vec2(step_uv.x, 0)).r - texture(shore, shore_uv - vec2(step_uv.x, 0)).r,
		                  texture(shore, shore_uv + vec2(0, step_uv.y)).r - texture(shore, shore_uv - vec2(0, step_uv.y)).r);
		vec3 bank = local_pos;
		bank.xz -= (d + 0.29) * slope / max(length(slope), 0.001);
		vec2 uv = ground_uv(bank);
		// At a convex pond corner the linear footprint includes water on
		// two sides. Read the projected land quarter at its centre instead.
		vec2 quarters = vec2(textureSize(coverage, 0));
		vec2 mask_uv = mix(uv, (floor(uv * quarters) + 0.5) / quarters, pond);
		vec2 weights = texture(coverage, mask_uv).rg;
		cover = smoothstep(0.68, 0.96, weights.r + pond * weights.g);
		vec3 n = NORMAL;
		vec3 base = texture(ground_colours, uv).rgb;
		land = to_linear(ground_detail(base, local_pos, n, mat3(VIEW_MATRIX))) * contact(local_pos);
	}
	float irregular = vnoise(vec3(pos * 2.1, 0.5));
	float rim = cover * (0.052 + 0.11 * irregular + 0.012 * sin(pos.x * 10.0 + pos.y * 9.0));
	// Leave more of the shoreline exposed on ponds.
	rim *= 1.0 - 0.48 * pond;
	float edge = d - rim;
	float lip = 0.105 + 0.037 * wave + sea * (0.065 + 0.05 * swell);
	float foam = 1.0 - smoothstep(0.008, 0.032 + aa, abs(edge - lip));
	float wash = 1.0 - smoothstep(0.0, lip + 0.08, edge);
	float breaking = (0.25 + 0.19 * sea) * foam * max(0.0, 0.62 + 0.26 * wave) + 0.09 * wash;
	// Break up the bright rim where waves meet steep stone.
	float steep = smoothstep(0.15, 0.8, bank_distances.g - d);
	breaking *= mix(1.0, 0.34 + 0.5 * irregular, steep);
	float light = max(0.235 * ripple, breaking * (1.0 - pond));
	vec3 surface = mix(water, vec3(0.68, 0.86, 0.83), light * top);
	surface *= 1.0 - 0.28 * cover * (1.0 - smoothstep(0.0, 0.095, edge));
	// The cut bank follows the pond even where a sand path meets it.
	if (pond * top > 0.0 && edge < 0.49) {
		surface = pond_bank(surface, edge, aa, pond * top);
	}
	land *= 1.0 - 0.37 * smoothstep(-0.045, 0.018, edge);
	ALBEDO = mix(surface, land, cover * (1.0 - smoothstep(-aa, aa, edge)));
	EMISSION = vec3(0.86, 0.95, 1.0) * shine * top;
	ROUGHNESS = 1.0;
}
