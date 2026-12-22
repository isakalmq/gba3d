// Water in a basin that a fountain falls into: a model's material named `water_pool`
// (WorldLighting), with the simple lines of the ponds and the sea (water.gdshader) in the
// teal the game gives its fountain.
// UV is the place on the surface from the middle, 1 being the ring where the water lands, UV2.x
// how far the basin's wall is, in the same units, and UV2.y the streams' width as in
// flow.gdshader; STREAMS of them land, evenly spread (tools/blender/overworld/rustboro_fountain.py).
shader_type spatial;

#include "res://assets/lighting/sun.gdshaderinc"

const float STREAMS = 8.0;
const vec3 EDGE = vec3(0.43, 0.56, 0.535), MIDDLE = vec3(0.40, 0.53, 0.505), PALE = vec3(0.64, 0.73, 0.73);
const vec3 FOAM = vec3(0.80, 0.88, 0.89), FOAM_SHADE = vec3(0.56, 0.66, 0.67);

float seed(vec2 cell) {
	vec3 v = fract(cell.xyx * vec3(0.1031, 0.1030, 0.0973));
	v += dot(v, v.yzx + 33.33);
	return fract((v.x + v.y) * v.z);
}

// The sea's star glints.
float glint(vec2 p) {
	vec2 cell = floor(p);
	float r = seed(cell);
	vec2 q = abs(fract(p) - 0.22 - 0.56 * vec2(r, seed(cell + 17.0)));
	float pulse = smoothstep(0.93, 1.0, sin(TIME * 1.8 + r * 57.0));
	return pulse * (1.0 - smoothstep(0.15, 0.30, sqrt(q.x) + sqrt(q.y * 0.77)));
}

void fragment() {
	float r = length(UV), around = atan(UV.y, UV.x), wall = UV2.x;
	float aa = fwidth(r);
	float sway = sin(around * 3.0 + TIME * 0.9) + sin(around * 5.0 - TIME * 1.3);
	vec3 water = mix(EDGE, MIDDLE, smoothstep(0.02, 0.42, wall + 0.02 * sway));
	// rings that widen from the landing, each an arc or two rather than a whole circle
	const float APART = 0.27;
	float step_out = (r + 0.012 * sway - 1.0) / APART - TIME * 0.55;
	float id = floor(step_out);
	float line = abs(fract(step_out) - 0.5) * APART;
	float arc = smoothstep(-0.25, 0.55, sin(around * 2.0 + id * 2.4) + 0.4 * sin(around * 3.0 - id));
	float ring = arc * (1.0 - smoothstep(0.010, 0.022 + aa, line / (0.4 + 0.6 * arc)));
	ring *= smoothstep(1.06, 1.16, r) * (1.0 - smoothstep(1.35, 1.75, r));
	// the pale line that laps at the wall, as along the coasts
	float lap = 1.0 - smoothstep(0.010, 0.022 + aa, abs(wall - 0.055 - 0.012 * sway));
	water = mix(water, PALE, max(0.55 * ring, 0.42 * lap));
	// foam where each stream lands: a scalloped collar under full streams, dots under trickles
	float turn = fract(around / TAU * STREAMS) - 0.5;
	float own = floor(around / TAU * STREAMS);
	float bob = 1.0 + 0.10 * sin(TIME * 4.0 + own * 1.9);
	float reach_along = (UV2.y + 0.065) * TAU / STREAMS;
	vec2 from_landing = vec2(turn * TAU / STREAMS * r / reach_along, (r - 1.0) / min(0.13, reach_along));
	float blob = length(from_landing) / bob;
	float soft = fwidth(blob);
	water = mix(water, FOAM_SHADE, 0.6 * (1.0 - smoothstep(1.45 - soft, 1.45 + soft, blob)));
	ALBEDO = mix(water, FOAM, 1.0 - smoothstep(1.0 - soft, 1.0 + soft, blob));
	EMISSION = vec3(0.86, 0.95, 1.0) * glint(UV * 1.7 + 0.3) * step(1.12, r);
	ROUGHNESS = 1.0;
}
