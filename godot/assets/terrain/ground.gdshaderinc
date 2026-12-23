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
// eight texels a tile: the lines between grounds (ground_edge). No line without the texture.
uniform sampler2D ground_edges : hint_default_transparent, filter_nearest, repeat_disable;
// a texel per ground class (row 0 its colour, row 1 its look) and per line (row 2 its rim, row 3 its band)
uniform sampler2D ground_palette : filter_nearest, repeat_disable;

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

// Some grounds end in a crisp, slightly ragged line with a darker rim, as in the games (sand, a
// pale path in the grass: ground_looks.json's "edges"). ground_edges (client/src/ground_edges.hpp)
// has the line's shape: which two classes meet at a texel, the first one's share, and which line.
// `base` holds the ground's blend already. Where it doesn't, the terrain has coloured the spot
// itself (a cliff, a bank), and the line would be drawn over that: leave it.
vec3 ground_edge(vec3 base, vec3 p, inout vec4 weights) {
	ivec2 size = textureSize(ground_edges, 0);
	vec2 at = ground_uv(p) * vec2(size) - 0.5;
	float aa = max(0.12 * length(fwidth(at)), 0.02);   // before any return: derivatives need every pixel
	vec2 f = fract(at);
	vec4 near[4];
	float share[4];
	int meet = -1, nearest = 0;   // the nearest texel where two grounds meet, and the nearest of all
	for (int i = 0; i < 4; i++) {
		ivec2 corner = ivec2(i & 1, i >> 1);
		near[i] = texelFetch(ground_edges, clamp(ivec2(floor(at)) + corner, ivec2(0), size - 1), 0);
		vec2 s = mix(1.0 - f, f, vec2(corner));
		share[i] = s.x * s.y;
		if (share[i] > share[nearest]) nearest = i;
		if (near[i].a > 0.0 && near[i].r != near[i].g && (meet < 0 || share[i] > share[meet])) meet = i;
	}
	vec4 here = near[meet < 0 ? nearest : meet];
	if (here.a == 0.0) return base;
	float own = smoothstep(0.05, 0.10, distance(base, texture(ground_colours, ground_uv(p)).rgb));
	if (own > 0.99) return base;
	float line = 0.0, total = 0.0;
	for (int i = 0; i < 4; i++) {
		if (near[i].a == 0.0) continue;
		line += share[i] * (near[i].r == here.r ? near[i].b : near[i].g == here.r ? 1.0 - near[i].b : 0.0);
		total += share[i];
	}
	line /= total;
	vec3 fixed_p = p + world_offset;
	float ragged = vnoise(vec3(fixed_p.x * 8.0, 0.0, fixed_p.z * 8.0)) - 0.5;
	float inside = smoothstep(0.5 - aa, 0.5 + aa, line + 0.16 * ragged);
	int over = int(here.r * 255.0 + 0.5), other = int(here.g * 255.0 + 0.5), number = int(here.a * 255.0 + 0.5);
	vec3 colour = texelFetch(ground_palette, ivec2(over, 0), 0).rgb;
	if (over != other && number < 255) {
		// the rim, and a softer band behind it
		vec4 rim_texel = texelFetch(ground_palette, ivec2(number - 1, 2), 0);
		vec4 band_texel = texelFetch(ground_palette, ivec2(number - 1, 3), 0);
		vec3 rim = rim_texel.rgb / rim_texel.a, band = band_texel.rgb / band_texel.a;   // over 1 lightens
		colour *= mix(rim, vec3(1.0), smoothstep(0.62 - aa, 0.70 + aa, line + 0.16 * ragged));
		colour *= mix(band, vec3(1.0), smoothstep(0.75, 1.0, line + 0.1 * ragged));
	}
	colour = mix(texelFetch(ground_palette, ivec2(other, 0), 0).rgb, colour, inside);
	vec4 look = mix(texelFetch(ground_palette, ivec2(other, 1), 0), texelFetch(ground_palette, ivec2(over, 1), 0), inside);
	weights = mix(look, weights, own);
	return mix(colour, base, own);
}

// Fallen leaves lying on the ground at `point`, `thick` of them (0-1): three to a square of a grid
// each, small pointed ovals turned any way, in the colours of the game's speckles. Where the
// litter ends there are fewer of them, not fainter ones. Too small to see, they are a tint.
const vec3 leaf_colours[4] = vec3[](vec3(0.76, 0.75, 0.60), vec3(0.85, 0.84, 0.62), vec3(0.66, 0.67, 0.44), vec3(0.78, 0.85, 0.46));

vec3 fallen_leaves(vec3 base, vec2 point, float thick) {
	const float squares = 4.6;   // of the grid, along a tile
	vec2 at = point * squares;
	float pixel = max(length(fwidth(at)), 0.0001);   // before the return: derivatives need every pixel
	if (thick < 0.01) return base;
	vec3 seen = base;
	for (int i = 0; i < 3; i++) {
		// each layer's grid is turned and shifted, so no rows show
		float turn = 0.4 + 1.1 * float(i);
		vec2 grid = mat2(vec2(cos(turn), sin(turn)), vec2(-sin(turn), cos(turn))) * at + 7.3 * float(i);
		vec3 cell = vec3(floor(grid), float(i) * 17.0);
		if (hash(cell + 3.1) > thick * 0.92) continue;
		vec2 off = fract(grid) - 0.5 - 0.36 * (vec2(hash(cell + 11.7), hash(cell + 23.9)) - 0.5);
		float way = 6.2832 * hash(cell + 41.3);
		off = vec2(cos(way) * off.x + sin(way) * off.y, cos(way) * off.y - sin(way) * off.x);
		float along = off.x / 0.31;
		float edge = 0.115 * (1.0 - along * along) - abs(off.y);
		vec3 leaf = leaf_colours[int(hash(cell + 57.1) * 3.999)];
		seen = mix(seen, leaf * (off.y > 0.0 ? 1.0 : 0.93), smoothstep(-0.5 * pixel, 0.5 * pixel, edge));
	}
	return mix(seen, mix(base, vec3(0.76, 0.78, 0.53), 0.45 * thick), smoothstep(0.35, 0.9, pixel));
}

// Small flat stones and clods in the soil at `point`, `thick` of them (0-1), in the soil's own
// colour: lighter where the light falls on their far side, and dark along the near one, as the
// games' dashes are. Two sizes, each on a grid with every other row shifted. Too small to see,
// they even out to the soil's colour.
vec3 small_stones(vec3 base, vec2 point, float thick) {
	const vec2 grids[2] = vec2[](vec2(2.3, 3.4), vec2(4.7, 6.6));   // squares along a tile, east and south
	float pixel = max(length(fwidth(point)), 0.0001);   // before the return: derivatives need every pixel
	if (thick < 0.01) return base;
	vec3 seen = base;
	for (int i = 0; i < 2; i++) {
		vec2 at = point * grids[i] + 5.3 * float(i);
		at.x += 0.5 * mod(floor(at.y), 2.0);
		vec3 cell = vec3(floor(at), 31.0 + float(i) * 17.0);
		if (hash(cell + 3.1) > thick * 0.62) continue;
		vec2 off = fract(at) - 0.5 - 0.34 * (vec2(hash(cell + 11.7), hash(cell + 23.9)) - 0.5);
		off.y += 0.22 * (hash(cell + 41.3) - 0.5) * off.x;   // lying a little askew
		vec2 size = vec2(0.20 + 0.13 * hash(cell + 57.1), 0.17 + 0.07 * hash(cell + 71.9));
		float soft = pixel * grids[i].y / size.y;
		float body = length(off / size) + 0.12 * (vnoise(vec3(at * 5.0, 9.0)) - 0.5);
		float under = length((off - vec2(0.02, 0.07)) / (size * 1.04));
		float shown = 1.0 - smoothstep(0.25, 0.8, pixel * grids[i].y);
		seen = mix(seen, base * vec3(0.84, 0.81, 0.83), shown * (1.0 - smoothstep(1.0 - soft, 1.0 + soft, under)));
		vec3 stone = base * mix(vec3(1.10, 1.10, 1.09), vec3(0.98, 0.97, 0.98), smoothstep(-0.7, 0.5, off.y / size.y));
		seen = mix(seen, stone, shown * (1.0 - smoothstep(1.0 - soft, 1.0 + soft, body)));
	}
	return seen;
}

vec3 ground_detail(vec3 base, vec3 p, inout vec3 normal, mat3 view_rotation) {
	vec4 weights = texture(coverage, ground_uv(p));
	base = ground_edge(base, p, weights);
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
	vec3 grass_detail = vec3(blades * 0.16);   // the lawn's colour is its class's (ground_looks.json)
	// the painted sand's light and dark patches and its pebbles, without its orange
	vec3 sand_detail = vec3(dot(sand - vec3(0.97, 0.78, 0.46), vec3(0.3, 0.5, 0.2)) * 0.30);
	base = base * ground_mottle(p) + weights.r * grass_detail + weights.g * sand_detail;
	return fallen_leaves(small_stones(base, p.xz, weights.a), p.xz, weights.b);
}
