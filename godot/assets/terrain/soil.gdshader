// The soft soil berries grow in: a model's material named `soft_soil` (WorldTerrain's Grounds;
// tools/blender/overworld/ground_patches.py). Loose crumbly earth that is darker and damper where it
// slopes down to the lawn. The edge is cut out in the shape of the blades that hang over the terrain's
// own paths (grass_fringe), so that the lawn under the bed seems to grow over it.
// UV.x is the distance from the bed's edge in tiles, UV.y how light the soil is: 0.5, and less or more on
// its clods, whose UV.x is 1 and their number.
shader_type spatial;

#include "res://assets/terrain/ground.gdshaderinc"
#include "res://assets/lighting/sun.gdshaderinc"

const vec3 SOIL = vec3(0.700, 0.605, 0.590);
const float BED_SOIL = 13.0 / 255.0;   // GroundLook::Pattern::BedSoil
const vec3 LUMA = vec3(0.3, 0.5, 0.2);

const float CLODS = 0.55;   // how many of a tile's clods show

varying vec3 world_pos;

float heap(vec2 p) {
	return vnoise(vec3(p * 4.5, 12.0));
}

void vertex() {
	// Others on each tile, so that a long bed's tiles differ: the rest lie under the ground.
	vec2 tile = floor(MODEL_MATRIX[3].xz + world_offset.xz);
	if (UV.x > 0.99 && hash(vec3(tile, round(UV.x))) > CLODS) VERTEX.y -= 0.3;
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 point = world_pos.xz + world_offset.xz;
	vec2 dx = dFdx(point), dy = dFdy(point);
	float pixel = max(length(dx), length(dy));
	float from_edge = UV.x;

	// how from_edge changes along the world's axes, from how it changes on the screen
	float turn = dx.x * dy.y - dx.y * dy.x;
	vec2 on_screen = vec2(dFdx(from_edge), dFdy(from_edge));
	vec2 slope = vec2(on_screen.x * dy.y - on_screen.y * dx.y, on_screen.y * dx.x - on_screen.x * dy.x)
			/ (abs(turn) < 1e-9 ? 1e-9 : turn);

	// Lumpy in places and nearly smooth in others, so that the picture's repeats don't show.
	float patches = vnoise(vec3(point * 2.3, 6.0));
	float crumbly = mix(0.45, 1.25, smoothstep(0.25, 0.75, patches));
	vec3 crumbs = painted(BED_SOIL, point, dx, dy).rgb;
	const float step_size = 0.02;
	float east = dot(painted(BED_SOIL, point + vec2(step_size, 0.0), dx, dy).rgb, LUMA);
	float south = dot(painted(BED_SOIL, point + vec2(0.0, step_size), dx, dy).rgb, LUMA);
	float here = dot(crumbs, LUMA);

	// mostly light and dark: the sun would turn the picture's own reds pink
	vec3 soil = SOIL + mix(vec3(here), crumbs, 0.4) * crumbly;
	soil *= 0.97 + 0.07 * patches;
	soil *= mix(vec3(0.80, 0.74, 0.79), vec3(1.0), smoothstep(0.02, 0.17, from_edge + 0.05 * (patches - 0.5)));
	soil *= 1.0 + 0.75 * (UV.y - 0.5);

	float ragged = vnoise(vec3(point.x * 8.0, 0.0, point.y * 8.0)) - 0.5;
	// grass_fringe's blades are in shares of an outline about a quarter tile wide
	float blades = 0.30 * grass_fringe(point, slope, pixel, ragged);
	float tip = blades - from_edge;
	float aa = max(0.012, 0.7 * pixel);
	// Past their tips the terrain's own lawn shows, whatever it looks like there. The pixel on the
	// line is the lawn's plain colour, to keep it smooth.
	if (tip > 0.0) discard;
	float lawn = smoothstep(-aa, aa, tip);
	// the blades' shadow on the earth
	soil *= 1.0 - 0.26 * (1.0 - smoothstep(0.0, 0.055, -tip));

	vec3 grass = texture(ground_colours, ground_uv(world_pos)).rgb;
	// small crumbs, and the soft hollows and heaps a spade leaves
	vec2 heaps = vec2(heap(point - vec2(0.05, 0.0)) - heap(point + vec2(0.05, 0.0)),
	                  heap(point - vec2(0.0, 0.05)) - heap(point + vec2(0.0, 0.05)));
	vec2 tilt = vec2(here - east, here - south) * 2.0 * crumbly + heaps * smoothstep(0.03, 0.15, from_edge);
	vec3 relief = mat3(VIEW_MATRIX) * vec3(tilt.x, 0.0, tilt.y);
	NORMAL = normalize(NORMAL + relief);
	ALBEDO = to_linear(clamp(mix(soil, grass, lawn), 0.0, 1.0)) * contact(world_pos);
	ROUGHNESS = 1.0;
}
