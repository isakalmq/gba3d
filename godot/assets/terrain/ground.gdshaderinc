// What the terrain (terrain.gdshader) and models standing in the ground (ground.gdshader:
// a ledge's grass) share, so their ground looks the same: noise, the ground's mottle, and
// the colours' conversion (the colours are sRGB, as the GBA shows them).

#include "res://assets/terrain/noise.gdshaderinc"

vec3 to_linear(vec3 c) {
	return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c));
}

// the ground's faint mottle, a factor on its colour at world position p
float ground_mottle(vec3 p) {
	return 0.965 + 0.07 * vnoise(vec3(p.x * 1.8, 0.0, p.z * 1.8));
}
// one texel per quarter tile, sRGB with pattern index in alpha; texel (0, 0) is the quarter at ground_origin
uniform sampler2D ground_colours : filter_linear, repeat_disable;
uniform vec3 world_offset; // map origin in the connected world
uniform vec2 ground_origin;   // world X and Z of the region's north-west corner
uniform vec2 ground_size;     // the region's size, in tiles
uniform sampler2D meadow : filter_linear_mipmap, repeat_disable;

uniform sampler2D contact_shade : hint_default_black, filter_linear_mipmap, repeat_disable;
uniform bool enhanced_shade = false;
uniform sampler2D ground_environment : filter_linear, repeat_disable;
uniform sampler2D coverage : filter_linear, repeat_disable;
// eight texels a tile: the lines between grounds (ground_edge). No line without the texture.
uniform sampler2D ground_edges : hint_default_transparent, filter_nearest, repeat_disable;
// a texel per ground class (row 0 its colour, row 1 its look) and per line (row 2 its rim, row 3 its band)
uniform sampler2D ground_palette : filter_nearest, repeat_disable;
uniform vec3 sett_tint;

vec2 ground_uv(vec3 p) {
	return (p.xz - ground_origin) / ground_size;
}

// Shade the ground at the footprint, with a little cool skylight left in it.
vec3 contact(vec3 p) {
	return vec3(1.0) - textureLod(contact_shade, ground_uv(p), 0.0).r * vec3(0.46, 0.40, 0.30);
}

// The atlas's upper half holds grass and sand side by side, and turf in its alpha; its lower half the
// painted grounds. Keep a gutter for mip filtering.
vec2 sand_uv(vec2 point) {
	vec2 uv = abs(fract((point + vec2(1.7, 3.2)) / 12.0) * 2.0 - 1.0);
	return (uv * 0.94 + 0.03) * 0.5;
}

uniform float grass_normal_strength : hint_range(0.0, 2.0, 0.05) = 0.55;

// Keep the derivatives continuous at the atlas join. The gutter holds
// wrapped pixels, so neighbouring samples also agree along the seam.
vec3 lawn_sample(vec2 point, vec2 dx, vec2 dy) {
	vec2 uv = fract(point / 13.0) * 0.47 + 0.015;
	return textureGrad(meadow, uv, dx, dy).rgb;
}

// GroundLook::Pattern is categorical. Decode before interpolating at an outline: herringbone, diamond
// setts, quay, gravel.
vec4 pattern_weights(float index) {
	int pattern = int(index * 255.0 + 0.5);
	return vec4(float(pattern == 1), float(pattern == 5), float(pattern == 3), float(pattern == 4));
}

float turf_weight(float index) {
	return float(int(index * 255.0 + 0.5) == 6);
}

// The two fields share a sampler. Stop half a texel short of their common edge
// so a sample outside the map never picks up the opposite panel.
vec2 environment_uv(vec3 p) {
	float inset = 0.5 / ground_size.y;
	vec2 uv = ground_uv(p);
	return vec2(uv.x, 0.5 * clamp(uv.y, inset, 1.0 - inset));
}

// Canopy, eroding stone, fresh water and salt water.
vec4 surroundings(vec2 uv) {
	return textureLod(ground_environment, uv + vec2(0.0, 0.5), 0.0);
}

// Turf, loose sand and soil. Decode before mixing at a grass fringe so
// a wet beach stops at the silhouette of each blade.
vec3 surface_weights(float index, float sand) {
	int pattern = int(index * 255.0 + 0.5);
	bool soil = pattern == 9 || pattern == 11 || pattern == 12;
	return vec3(turf_weight(index), float(pattern == 4 || pattern == 10),
	            max(float(soil), smoothstep(0.5, 1.0, sand)));
}

// Shallow plates break through the turf near stone. Keep the seams
// open for blades, and taper down to isolated chips away from a face.
vec3 exposed_plates(vec3 base, vec2 p, float pixel, float amount, inout vec4 weights) {
	if (amount < 0.02) return base;
	float deposit = vnoise(vec3(p * 1.12, 21.3));
	float grain = vnoise(vec3(p * 8.5, 12.1)) - 0.5;
	float cover = smoothstep(0.52, 1.02, deposit + 0.35 * amount + 0.23 * grain);
	weights.a = max(weights.a, amount * (0.25 + 0.70 * cover));
	vec2 q = vec2(p.x + 0.31 * p.y, p.y - 0.31 * p.x) * vec2(1.95, 3.38);
	q += vec2(0.39 * grain, 0.53 * deposit);
	q.x += floor(q.y) * 0.43;
	vec3 cell = vec3(floor(q), 17.6);
	vec2 local = fract(q) - 0.5;
	local += (vec2(hash(cell), hash(cell + 1.3)) - 0.5) * 0.15;
	float turn = 1.8 * (hash(cell + 5.3) - 0.5);
	vec2 axis = vec2(cos(turn), sin(turn));
	vec2 d = abs(vec2(dot(local, axis), dot(local, vec2(-axis.y, axis.x)))) * vec2(0.94, 1.14);
	float edge = max(max(d.x, d.y), 0.72 * d.x + 0.69 * d.y);
	float size = (0.18 + 0.19 * hash(cell + 4.1)) * cover * sqrt(amount);
	float aa = max(pixel * 2.4, 0.014);
	float slab = 1.0 - smoothstep(size - aa, size + aa, edge);
	float foot = 1.0 - smoothstep(size, size + aa + 0.09, edge);
	float bevel = smoothstep(size - 0.11, size, edge) * (local.y + 0.45 * local.x);
	vec3 plate = vec3(dot(base, vec3(0.30, 0.54, 0.16))) * vec3(1.02, 0.965, 0.91);
	plate += 0.11 * grain - 0.21 * bevel + 0.09 * (hash(cell + 2.7) - 0.5);
	float fade = smoothstep(0.03, 0.14, size) * (1.0 - smoothstep(0.08, 0.17, pixel));
	return mix(base * (1.0 - 0.12 * fade * foot), plate, slab * fade * 0.77);
}

vec3 loose_ground(vec2 p, vec2 surface, vec4 field, vec4 around, inout vec4 weights) {
	float grain = vnoise(vec3(p * 1.24, 17.0)) - 0.5;
	float fleck = vnoise(vec3(p * 5.3, 5.0)) - 0.5;
	float wear = smoothstep(0.2, 0.9, field.b + 0.32 * grain);
	float cover = clamp(surface.x + surface.y, 0.0, 1.0);
	float verge = cover * (1.0 - wear);
	// Loose material gathers at the foot of rock and under trees.
	float pocket = smoothstep(0.22, 0.74, grain + 0.5 + 0.37 * fleck);
	weights.a *= 1.0 - 0.8 * cover * wear;
	weights.a = max(weights.a, verge * pocket * (0.65 * around.g + 0.16 * field.b));
	weights.b = max(weights.b, verge * pocket * around.r * 0.24);
	vec3 colour = surface.x * vec3(0.018, 0.007, -0.01);
	colour -= surface.y * smoothstep(0.18, 0.84, field.a + 0.24 * grain) * vec3(0.135, 0.12, 0.099);
	colour += cover * wear * vec3(0.044, 0.035, 0.023);
	colour -= verge * (0.06 * around.r + 0.05 * around.g + 0.068 * field.b);
	return colour + cover * (grain * 0.032 + fleck * 0.021) * (1.0 - 0.7 * wear);
}

// GroundLook::Pattern::Cobbles, and the first of the numbers that also say which piece of the paving a
// quarter tile shows (client/src/ground_pieces.hpp).
const int COBBLES = 2;
const int PIECES = 32;

// One of the cobbles' pieces, a tile each: four by four in the last cell of the atlas's lower half
// (tools/cobble_pieces.py). The rest as in painted().
vec4 paving_piece(int piece, vec2 point, vec2 dx, vec2 dy) {
	const float gutter = 0.08;
	vec2 corner = vec2(float(piece % 4), float(piece / 4));
	vec2 uv = (vec2(3.0) + (corner + fract(point) * (1.0 - 2.0 * gutter) + gutter) * 0.25) * 0.25;
	float scale = (1.0 - 2.0 * gutter) * 0.0625;
	return vec4(textureGrad(meadow, uv, dx * scale, dy * scale).rgb - 128.0 / 255.0, 1.0);
}

// A painted ground (GroundLook::Pattern from Ash on) at `point`: its light and dark around the class's
// colour, and 1 in alpha; zero for any other pattern. Each has a cell of the atlas's lower half, four by
// two, that repeats every four tiles (tools/ground_textures.py). `dx` and `dy` are the point's derivatives.
vec4 painted(float index, vec2 point, vec2 dx, vec2 dy) {
	int pattern = int(index * 255.0 + 0.5);
	if (pattern == COBBLES || pattern >= PIECES) return paving_piece(max(pattern - PIECES, 0), point, dx, dy);
	int cell = pattern - 7;
	if (cell < 0) return vec4(0.0);
	const float tiles = 4.0;
	vec2 corner = vec2(float(cell % 4), float(2 + cell / 4));
	vec2 uv = (corner + fract(point / tiles) * 0.94 + 0.03) * 0.25;
	float scale = 0.94 * 0.25 / tiles;
	return vec4(textureGrad(meadow, uv, dx * scale, dy * scale).rgb - 128.0 / 255.0, 1.0);
}

// The outline's share changes from 0 to 1 in roughly a quarter tile. Extend
// the lawn a little past its midpoint, in uneven groups of pointed blades.
// The four shares already fetched for the outline give its gradient, so
// blades follow bends without picking a different axis at every corner.
float grass_fringe(vec2 p, vec2 gradient, float pixel, float ragged) {
	float clump = smoothstep(0.18, 0.8, vnoise(vec3(p * 2.8, 4.1)));
	vec2 across = vec2(p.x + 0.19 * p.y, p.y - 0.24 * p.x);
	vec2 phase = across * 7.0 + 0.75 * ragged + clump;
	// Random lengths along each axis meet at the base of each blade.
	vec2 height = vec2(hash(vec3(floor(phase.x), 5.0, 7.0)), hash(vec3(floor(phase.y), 3.0, 9.0)));
	vec2 blades = (1.0 - abs(fract(phase) * 2.0 - 1.0)) * (0.25 + 0.75 * height);
	float along_x = smoothstep(0.15, 0.85, abs(gradient.y) / max(0.001, abs(gradient.x) + abs(gradient.y)));
	float blade = mix(blades.y, blades.x, along_x);
	// Resolve to the average length when a blade gets smaller than a pixel.
	blade = mix(blade, 0.31, smoothstep(0.025, 0.08, pixel));
	return (0.04 + 0.12 * clump) + (0.22 + 0.25 * clump) * blade;
}

// A warm tip and a narrow shadow on the surface beneath it.
vec3 grass_tip(float tip, float spread, float aa) {
	float shade = 1.0 - smoothstep(0.0, 0.115 + aa, abs(tip + 0.07));
	float light = smoothstep(0.055, 0.26, spread) * (1.0 - smoothstep(0.02, 0.19, abs(tip - 0.09)));
	return (light * vec3(0.086, 0.054, -0.035) - shade * vec3(0.105, 0.075, 0.06));
}

// Some grounds end in a crisp, slightly ragged line with a darker rim, as in the games (sand, a
// pale path in the grass: ground_looks.json's "edges"). ground_edges (client/src/ground_edges.hpp)
// has the line's shape: which two classes meet at a texel, the first one's share, and which line.
// `base` holds the ground's blend already. Where it doesn't, the terrain has coloured the spot
// itself (a cliff, a bank), and the line would be drawn over that: leave it.
vec3 ground_edge(vec3 base, vec3 p, inout vec4 weights, inout vec4 patterns, inout vec3 surface,
		inout vec4 paint, float quarter) {
	vec2 dx = dFdx(p.xz), dy = dFdy(p.xz);   // before any return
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
	vec4 side = vec4(0.0);
	float line = 0.0, total = 0.0;
	for (int i = 0; i < 4; i++) {
		if (near[i].a == 0.0) continue;
		side[i] = near[i].r == here.r ? near[i].b : near[i].g == here.r ? 1.0 - near[i].b : 0.0;
		line += share[i] * side[i];
		total += share[i];
	}
	line /= total;
	vec3 fixed_p = p + world_offset;
	float ragged = vnoise(vec3(fixed_p.x * 8.0, 0.0, fixed_p.z * 8.0)) - 0.5;
	int over = int(here.r * 255.0 + 0.5), other = int(here.g * 255.0 + 0.5), number = int(here.a * 255.0 + 0.5);
	vec4 front = texelFetch(ground_palette, ivec2(over, 0), 0);
	vec4 back = texelFetch(ground_palette, ivec2(other, 0), 0);
	vec4 front_look = texelFetch(ground_palette, ivec2(over, 1), 0);
	vec4 back_look = texelFetch(ground_palette, ivec2(other, 1), 0);
	float boundary = line + 0.16 * ragged;
	float rim_line = boundary;
	vec3 tint = vec3(1.0);
	// A turf-to-lawn change is grass on both sides. A numbered edge
	// with lawn on just one side can grow out over the other material.
	float lawns = front_look.r + turf_weight(front.a) - back_look.r - turf_weight(back.a);
	if (number < 255 && abs(lawns) > 0.5 && line > 0.0 && line < 1.0) {
		vec2 gradient = vec2(mix(side.y - side.x, side.w - side.z, f.y),
		                     mix(side.z - side.x, side.w - side.y, f.x));
		float pixel = max(length(dx), length(dy));
		// In GroundLook::Pattern the painted surfaces from TroddenGrass
		// through DirtPath take the same longer blades as loose sand.
		int path = int((lawns > 0.0 ? back.a : front.a) * 255.0 + 0.5);
		bool soft = front_look.g + back_look.g > 0.0 || (path >= 9 && path <= 12);
		float spread = grass_fringe(fixed_p.xz, gradient, pixel, ragged) * (soft ? 1.0 : 0.5);
		// Keep the rim at the roots. Fade out at the extent of the outline
		// so even the longest blades cast no rectangular mark on the path.
		float fade = 1.0 - smoothstep(0.35, 0.5, abs(line - 0.5));
		float direction = sign(lawns);
		boundary += spread * direction * fade;
		rim_line += 0.04 * direction * fade;
		aa = max(aa, min(pixel * 2.0, 0.14));
		tint += fade * grass_tip(direction * (boundary - 0.5), spread, aa);
	}
	float inside = smoothstep(0.5 - aa, 0.5 + aa, boundary);
	patterns = mix(mix(pattern_weights(back.a), pattern_weights(front.a), inside), patterns, own);
	surface = mix(mix(surface_weights(back.a, back_look.g), surface_weights(front.a, front_look.g), inside), surface, own);
	// the paving's piece is its quarter tile's own
	bool piece = quarter * 255.0 + 0.5 >= float(PIECES);
	float front_paint = piece && int(front.a * 255.0 + 0.5) == COBBLES ? quarter : front.a;
	float back_paint = piece && int(back.a * 255.0 + 0.5) == COBBLES ? quarter : back.a;
	paint = mix(mix(painted(back_paint, fixed_p.xz, dx, dy), painted(front_paint, fixed_p.xz, dx, dy), inside), paint, own);
	vec3 colour = front.rgb;
	if (over != other && number < 255) {
		// the rim, and a softer band behind it
		vec4 rim_texel = texelFetch(ground_palette, ivec2(number - 1, 2), 0);
		vec4 band_texel = texelFetch(ground_palette, ivec2(number - 1, 3), 0);
		vec3 rim = rim_texel.rgb / rim_texel.a, band = band_texel.rgb / band_texel.a;   // over 1 lightens
		colour *= mix(rim, vec3(1.0), smoothstep(0.62 - aa, 0.70 + aa, rim_line));
		colour *= mix(band, vec3(1.0), smoothstep(0.75, 1.0, rim_line - 0.06 * ragged));
	}
	colour = mix(back.rgb, colour, inside) * tint;
	vec4 look = mix(back_look, front_look, inside);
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

// On a diagonal grid, each pair of adjacent bands forms a row of 2:1 bricks.
// Turn the next pair across the first and stagger their ends by one cell.
float herringbone(vec2 point, float pixel) {
	vec2 grid = vec2(point.x + point.y, point.y - point.x) * 2.0;
	vec2 cell = floor(grid);
	float band = mod(cell.x - cell.y, 4.0);
	bool across = band < 2.0;
	vec2 local = fract(grid);
	if (!across) local = local.yx;
	local.x += across ? band : 3.0 - band;
	vec2 edge = min(local, vec2(2.0, 1.0) - local);
	// Worn mortar varies along the joint while the faces stay even.
	float wear = vnoise(vec3(point * 9.0, 4.0));
	float width = mix(0.034, 0.083, wear);
	float feather = sqrt(0.085 * 0.085 + 2.0 * pixel * pixel);
	float joint = 1.0 - smoothstep(width - feather, width + feather, min(edge.x, edge.y));
	return -0.055 * joint * (1.0 - smoothstep(0.08, 0.2, pixel));
}

// Flat grains about two pixels wide at map zoom. Scatter them in world space
// so dirt can cross a joint without tinting the entire brick.
float grit(vec2 point, float pixel, float density) {
	vec2 grid = point * 4.0;
	vec3 cell = vec3(floor(grid), 7.0);
	if (hash(cell) >= density) return 0.0;
	vec2 centre = 0.23 + 0.54 * vec2(hash(cell + 3.1), hash(cell + 9.7));
	float radius = 0.10 + 0.06 * hash(cell + 5.3);
	float d = length((fract(grid) - centre) * vec2(0.9, 1.25));
	float aa = max(pixel * 1.5, 0.001);
	return (1.0 - smoothstep(radius - aa, radius + aa, d)) * (1.0 - smoothstep(0.05, 0.12, pixel));
}

// The quay has light rectangular stones in staggered courses, with darker joints.
float quay(vec2 point, float pixel) {
	vec2 grid = point * vec2(2.0, 4.0);
	grid.x += 0.5 * mod(floor(grid.y), 2.0);
	vec2 edge = (0.5 - abs(fract(grid) - 0.5)) * vec2(0.5, 0.25);
	float aa = max(pixel * 0.38, 0.001);
	float joint = 1.0 - smoothstep(0.028 - aa, 0.028 + aa, min(edge.x, edge.y));
	float shade = 0.024 * (hash(vec3(floor(grid), 3.0)) - 0.5);
	return (shade - 0.040 * joint) * (1.0 - smoothstep(0.08, 0.18, pixel));
}

// Staggered stones set into the same lawn that surrounds the paving.
vec3 diamond_setts(vec3 base, vec2 point, float pixel, float diamonds, inout float lawn_weight) {
	vec2 grid = point + vec2(0.5, 0.25);
	vec2 a = abs(fract(grid) - 0.5);
	vec2 b = abs(fract(grid + 0.5) - 0.5);
	float distance_to_centre = min(a.x + 2.0 * a.y, b.x + 2.0 * b.y);
	float feather = max(pixel * 1.7, 0.03);
	float face = 1.0 - smoothstep(0.46 - feather, 0.46 + feather, distance_to_centre);
	float visible = 1.0 - smoothstep(0.09, 0.20, pixel);
	float grooves = cos(point.x * 6.283185 * 8.0) * (1.0 - smoothstep(0.03, 0.085, pixel));
	// A shallow contact shadow beds each stone into the turf.
	float contact_shadow = max(0.0, 1.0 - smoothstep(0.46, 0.58 + feather, distance_to_centre) - face);
	float stone = mix(0.42, face, visible);
	// Both sides of the paving outline start with full lawn coverage.
	// Only the area occupied by stone replaces grass.
	lawn_weight = max(0.0, lawn_weight - diamonds * stone);
	vec3 stone_detail = vec3(0.034, 0.022, 0.024) + vec3(0.021, 0.021, 0.014) * grooves;
	return base + diamonds * (stone * (sett_tint + stone_detail) - 0.026 * visible * contact_shadow);
}

// Thick short grass, blade by blade, as light and dark around the class's colour. The blades are the meadow
// atlas's alpha (tools/turf_texture.py), 10 by 5 tiles that repeat, inside a gutter for mip filtering.
// A blade's tip pales towards mint and the gaps turn a deeper green, so red changes most.
vec3 turf(vec2 point) {
	const vec2 size = vec2(10.0, 5.0);
	vec2 at = point / size;
	const vec2 half_height = vec2(1.0, 0.5);
	float blade = textureGrad(meadow, (fract(at) * 0.94 + 0.03) * half_height, dFdx(at) * 0.94 * half_height,
			dFdy(at) * 0.94 * half_height).a - 0.5;
	return blade * vec3(0.40, 0.17, 0.27);
}

// A small fan of tapered strokes in the lawn's painted style. The whole
// fan fits in one jittered cell. Fade it before its tips alias at distance.
vec3 lawn_blades(vec2 point, float growth, float pixel) {
	vec2 cluster = vec2(point.x + 0.21 * point.y, point.y - 0.21 * point.x) * 3.6;
	// Bend the rows in two directions and leave gaps between clumps.
	cluster += 1.25 * vec2(vnoise(vec3(point * 1.54, 2.4)), vnoise(vec3(point * 1.31, 5.2)));
	vec2 cell = floor(cluster);
	float seed = hash(vec3(cell, 2.7));
	float density = hash(vec3(cell, 7.3));
	float lean = hash(vec3(cell, 8.2)) - 0.5;
	vec2 q = fract(cluster) - vec2(0.5 + 0.46 * lean, 0.68 + 0.23 * seed);
	float height = (0.16 + 0.54 * growth) * (0.58 + 0.42 * seed);
	float t = clamp(-q.y / height, 0.0, 1.0);
	float aa = max(pixel * 2.1, 0.015);
	// A centre blade and a shorter one leaning out on each side.
	float x = q.x - lean * t * 0.18;
	float centre = abs(x) - 0.083 * (1.0 - t);
	float sides = abs(abs(x) - 0.05 - 0.18 * t) - 0.065 * (1.0 - t);
	float edge = min(max(centre, -q.y - height), max(sides, -q.y - 0.72 * height));
	float ink = 1.0 - smoothstep(-aa, aa, max(edge, q.y));
	vec3 tip = mix(vec3(0.13, 0.16, 0.05), vec3(0.25, 0.21, 0.015), seed);
	vec3 colour = mix(vec3(-0.119, -0.107, -0.076), tip, smoothstep(0.18, 0.94, t));
	float fade = smoothstep(0.1, 0.62, density) * (1.0 - smoothstep(0.025, 0.078, pixel));
	return ink * colour * smoothstep(0.2, 0.9, growth) * fade;
}

vec3 ground_detail(vec3 base, vec3 p, inout vec3 normal, mat3 view_rotation, out float lawn_cover, out float sand_cover) {
	vec4 weights = texture(coverage, ground_uv(p));
	ivec2 size = textureSize(ground_colours, 0);
	ivec2 cell = clamp(ivec2(ground_uv(p) * vec2(size)), ivec2(0), size - 1);
	vec4 material = texelFetch(ground_colours, cell, 0);
	vec4 patterns = pattern_weights(material.a);
	vec3 surface = surface_weights(material.a, weights.g);
	vec2 ground_point = p.xz + world_offset.xz;
	vec4 paint = painted(material.a, ground_point, dFdx(p.xz), dFdy(p.xz));
	base = ground_edge(base, p, weights, patterns, surface, paint, material.a);
	float grass = surface.x;
	vec2 env_uv = environment_uv(p);
	vec4 field = vec4(0.0);
	if (weights.r > 0.0 || (enhanced_shade && surface.y + surface.z > 0.0)) {
		field = textureLod(ground_environment, env_uv, 0.0);
	}
	sand_cover = surface.y;
	lawn_cover = clamp(weights.r + grass, 0.0, 1.0);
	// Coverage belongs to this map. Keep the pattern fixed across map transitions.
	p += world_offset;
	float pixel = length(fwidth(p.xz));
	if (patterns.y > 0.0) base = diamond_setts(base, p.xz, pixel, patterns.y, weights.r);
	base += grass * turf(p.xz) + paint.rgb;
	if (patterns.x > 0.0) base += vec3(patterns.x * herringbone(p.xz, pixel));
	if (patterns.z > 0.0) base += vec3(patterns.z * quay(p.xz, pixel));
	if (patterns.x + patterns.w > 0.0) {
		float dirt = grit(p.xz, pixel, mix(0.065, 0.42, patterns.w));
		base -= vec3(0.042 * dirt * (patterns.x + patterns.w));
	}
	if (patterns.w > 0.0) {
		// Patches of fine grains collect between the larger flecks.
		float grit_density = vnoise(vec3(p.xz * 2.6, 8.0));
		float grains = grit(p.xz * 1.55 + 3.7, pixel * 1.55, grit_density * 0.84);
		base += vec3(patterns.w * (0.024 * (0.5 - grit_density) - 0.038 * grains));
	}
	vec2 du = dFdx(p.xz) * (0.47 / 13.0), dv = dFdy(p.xz) * (0.47 / 13.0);
	vec3 lawn = lawn_sample(p.xz, du, dv);
	vec2 dx = vec2(0.045, 0.0);
	vec3 luma = vec3(0.55, 0.35, 0.10);
	vec2 slope = vec2(dot(lawn_sample(p.xz - dx, du, dv) - lawn_sample(p.xz + dx, du, dv), luma),
	                  dot(lawn_sample(p.xz - dx.yx, du, dv) - lawn_sample(p.xz + dx.yx, du, dv), luma));
	// Mint paths carry 155/255 grass coverage. Leave them almost flat.
	float growth = 0.42, moisture = 0.0;
	if (weights.r > 0.0) {
		growth = field.r;
		moisture = (field.g * 255.0 - 128.0) / 127.0;
		// Connected coordinates keep patches still across map boundaries.
		// Noise vanishes at both extremes, preserving the forest plateau.
		float patchiness = vnoise(vec3(p.xz * 0.78, 3.9)) - 0.5;
		growth += patchiness * growth * (1.0 - growth) * 1.3;
	}
	float amount = grass_normal_strength * pow(weights.r, 4.0) * (0.52 + growth);
	normal = normalize(normal + view_rotation * vec3(slope.x, 0.0, slope.y) * amount);
	// The paint supplies the variation around the class colour. Long grass
	// keeps its darker tint and the same coverage leaves paving stones clear.
	vec3 grass_detail = lawn - vec3(158.0, 200.0, 165.0) / 255.0;
	// Worn grass is warm and low contrast. Longer grass cools and deepens.
	grass_detail *= 0.57 + growth;
	// Even a closely cut verge can stay green beside fresh water.
	grass_detail += max(0.42 - growth, 0.0) * vec3(0.20, 0.06, -0.09) * (1.0 - max(moisture, 0.0));
	grass_detail += max(moisture, 0.0) * vec3(-0.056, 0.026, 0.023);
	grass_detail += max(-moisture, 0.0) * vec3(0.068, 0.005, -0.066);
	grass_detail -= max(growth - 0.42, 0.0) * vec3(0.19, 0.095, 0.055);
	if (enhanced_shade && weights.r > 0.0) {
		grass_detail += lawn_blades(p.xz, growth, pixel);
		// The footprint mask is map-local. Wind and blades stay fixed across connections.
		float shade = textureLod(contact_shade, ground_uv(p - world_offset), 3.0).r;
		float dapple = vnoise(vec3(p.xz * 1.6, TIME * 0.23));
		grass_detail -= smoothstep(0.0, 0.39, shade) * (0.8 + 0.4 * dapple) * vec3(0.112, 0.10, 0.045);
	}
	vec3 sand = texture(meadow, sand_uv(p.xz) + vec2(0.5, 0.0), 0.65).rgb;
	// the painted sand's light and dark patches and its pebbles, without its orange
	vec3 sand_detail = vec3(dot(sand - vec3(0.97, 0.78, 0.46), vec3(0.3, 0.5, 0.2)) * 0.30);
	// grass has its blades, and the mottle would only blotch it
	float even = patterns.x + 0.75 * patterns.w + grass + 0.8 * paint.a + 2.0 * weights.r;
	float mottle = mix(ground_mottle(p), 1.0, min(even, 1.0));
	base = base * mottle + weights.r * grass_detail + weights.g * sand_detail;
	if (enhanced_shade && surface.y + surface.z > 0.0) {
		base += loose_ground(p.xz, surface.yz, field, surroundings(env_uv), weights);
	}
	if (enhanced_shade && lawn_cover > 0.0) {
		float rubble = smoothstep(0.24, 0.96, surroundings(env_uv).g);
		base = exposed_plates(base, p.xz, pixel, rubble * lawn_cover * (1.0 - field.b), weights);
	}
	return fallen_leaves(small_stones(base, p.xz, weights.a), p.xz, weights.b);
}

vec3 ground_detail(vec3 base, vec3 p, inout vec3 normal, mat3 view_rotation) {
	float lawn_cover, sand_cover;
	return ground_detail(base, p, normal, view_rotation, lawn_cover, sand_cover);
}
