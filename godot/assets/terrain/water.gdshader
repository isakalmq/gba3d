shader_type spatial;

#include "res://assets/terrain/ground.gdshaderinc"
#include "res://assets/lighting/sun.gdshaderinc"

uniform sampler2D shore : filter_linear, repeat_disable;
uniform sampler2D water_styles : filter_linear, repeat_disable;
uniform sampler2D water_ledges : filter_linear, repeat_disable;
uniform sampler2D water_banks : filter_linear, repeat_disable;
uniform float reach;
uniform float inland;      // how far below zero the coast distance goes, in tiles
uniform float samples_per_tile;
uniform float grid_offset;
// The people mirrored in the water at reflection_height (WorldReflection::update), seen
// left to right reversed; transparent where no one is. reflecting is 0 while no reflecting
// water is in view.
uniform sampler2D reflection : source_color, filter_linear, repeat_disable;
uniform float reflecting = 0.0;
uniform float reflection_height = -1e6;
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
// soil stay fixed while the water moves. Wet earth darkens at the waterline.
vec3 cut_bank(vec3 surface, vec3 shade, float edge, float aa, float amount) {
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
	vec3 shaded = mix(surface, shade, shadow * 0.88);
	vec3 bank = mix(soil, shaded, smoothstep(width - aa, width + aa, edge));
	return mix(surface, bank, amount);
}

// A low ledge of the wall's rock along its foot, with a broken pale rim, and the wall's shade on
// the water beyond it: the game draws both in the water's tiles.
vec3 wall_ledge(vec3 surface, float edge, float aa, float amount) {
	float cut = vnoise(vec3(pos * 2.6, 3.1));
	float grain = vnoise(vec3(pos * 9.0, 5.2));
	float width = 0.20 + 0.08 * cut + 0.03 * (grain - 0.5);
	float face = edge / width;
	vec3 rock = mix(vec3(0.17, 0.085, 0.10), vec3(0.36, 0.20, 0.205), smoothstep(0.0, 0.45, face));
	rock *= 0.78 + 0.44 * vnoise(vec3(pos * 5.0, 8.3));
	float rim = smoothstep(0.56, 0.72, face + 0.3 * (grain - 0.5)) * (1.0 - smoothstep(0.86, 0.96, face));
	rock = mix(rock, vec3(0.74, 0.50, 0.45), 0.8 * rim);
	rock = mix(rock, vec3(0.12, 0.07, 0.10), smoothstep(0.90, 0.97, face));
	float shade = 1.0 - smoothstep(0.17, 0.30, edge - width);
	vec3 shaded = mix(surface, vec3(0.022, 0.075, 0.27), 0.72 * shade);
	return mix(surface, mix(rock, shaded, smoothstep(width - aa, width + aa, edge)), amount);
}

void fragment() {
	// Signed distance to the drawn coast (negative on a beach's land), and depth.
	vec2 bank_distances = texture(shore, shore_uv).rg * vec2(reach + inland, reach) - vec2(inland, 0.0);
	float d = bank_distances.r;
	vec2 uv_style = (local_pos.xz + grid_offset) / vec2(textureSize(water_styles, 0));
	vec4 style = texture(water_styles, uv_style);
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
	// The land a gentle coast reaches into the water with. Its ground textures
	// carry the land's ground on over the water tiles (Shoreline).
	float aa = max(fwidth(d), 0.008);
	float cover = 0.0;
	vec3 land = vec3(0.0);
	vec3 land_normal = NORMAL;
	if (d < 0.43 + 0.25 * pond && ground_size.x > 0.0 && top > 0.5) {
		cover = 1.0 - smoothstep(0.15, 0.8, bank_distances.g - max(d, 0.0));   // none at a steep bank
		vec3 base = texture(ground_colours, ground_uv(local_pos)).rgb;
		land = to_linear(clamp(ground_detail(base, local_pos, land_normal, mat3(VIEW_MATRIX)), 0.0, 1.0)) * contact(local_pos);
	}
	float irregular = vnoise(vec3(pos * 2.1, 0.5));
	// The coast already reaches into the water. Only roughen it a little.
	float rim = cover * (0.045 * (irregular - 0.5) + 0.01 * sin(pos.x * 10.0 + pos.y * 9.0));
	float edge = d - rim;
	float lip = 0.105 + 0.037 * wave + sea * (0.065 + 0.05 * swell);
	float foam = 1.0 - smoothstep(0.008, 0.032 + aa, abs(edge - lip));
	float wash = 1.0 - smoothstep(0.0, lip + 0.08, edge);
	float breaking = (0.25 + 0.19 * sea) * foam * max(0.0, 0.62 + 0.26 * wave) + 0.09 * wash;
	// Break up the bright rim where waves meet steep stone.
	float steep = smoothstep(0.15, 0.8, bank_distances.g - d);
	breaking *= mix(1.0, 0.34 + 0.5 * irregular, steep);
	// The sea in a cut bank, where it isn't a wall's foot.
	float bank = smoothstep(0.3, 0.7, texture(water_banks, uv_style).r / max(style.b, 0.001)) * (1.0 - steep);
	float light = max(0.235 * ripple, breaking * (1.0 - max(pond, bank)));
	vec3 surface = mix(water, vec3(0.68, 0.86, 0.83), light * top);
	surface *= 1.0 - 0.16 * cover * (1.0 - smoothstep(0.0, 0.095, edge));
	// The people mirrored where the game draws reflections, on the level of the water mirrored.
	// Under the bank and the land a coast carries over the water.
	float mirrored = reflecting * top * clamp(style.a / max(style.b, 0.001), 0.0, 1.0)
	               * (1.0 - smoothstep(0.02, 0.08, abs(local_pos.y - reflection_height)));
	if (mirrored > 0.0) {
		vec2 at = vec2(1.0 - SCREEN_UV.x, SCREEN_UV.y);
		at.x += 0.003 * sin(pos.y * 9.0 + TIME * 1.3) + 0.0015 * wave;
		vec4 image = texture(reflection, at);
		vec3 tinted = mix(image.rgb, image.rgb * vec3(0.55, 0.8, 1.05) + water * 0.25, 0.35);
		surface = mix(surface, tinted, image.a * mirrored * 0.75);
	}
	// The cut bank follows the pond even where a sand path meets it.
	if (pond * top > 0.0 && edge < 0.49) {
		surface = cut_bank(surface, vec3(0.128, 0.247, 0.415), edge, aa, pond * top);
	}
	if (bank * top > 0.0 && edge < 0.49) {
		surface = cut_bank(surface, vec3(0.04, 0.13, 0.36), edge, aa, bank * top);
	}
	float ledge = smoothstep(0.3, 0.7, texture(water_ledges, uv_style).r / max(style.b, 0.001)) * steep * top;
	if (ledge > 0.0 && edge < 0.65) {
		// None in front of a wall to the south: its lip hides the foot.
		vec2 step_z = vec2(0.0, 0.125 * samples_per_tile / float(textureSize(shore, 0).y));
		float southward = (texture(shore, shore_uv - step_z).r - texture(shore, shore_uv + step_z).r)
		                * (reach + inland) / 0.25;
		ledge *= 1.0 - smoothstep(0.35, 0.75, southward);
		surface = wall_ledge(surface, edge, aa, ledge);
		shine *= mix(1.0, smoothstep(0.4, 0.65, edge), ledge);
	}
	land *= 1.0 - 0.24 * smoothstep(-0.05, 0.018, edge);
	float ground = cover * (1.0 - smoothstep(-aa, aa, edge));
	ALBEDO = mix(surface, land, ground);
	NORMAL = normalize(mix(NORMAL, land_normal, ground));
	EMISSION = vec3(0.86, 0.95, 1.0) * shine * top;
	ROUGHNESS = 1.0;
}
