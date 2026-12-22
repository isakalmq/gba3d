// Water in a basin that a fountain falls into: a model's material named `water_pool`
// (WorldLighting), in the colours and simple lines of the ponds and the sea (water.gdshader).
// UV is the place on the surface from the middle, 1 being the ring where the water lands, and
// UV2.x how far the basin's wall is, in the same units
// (tools/blender/overworld/rustboro_fountain.py).
shader_type spatial;

#include "res://assets/lighting/sun.gdshaderinc"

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
	vec3 water = mix(vec3(0.245, 0.603, 0.60), vec3(0.235, 0.50, 0.66), smoothstep(0.02, 0.42, wall + 0.02 * sway));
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
	water = mix(water, vec3(0.68, 0.86, 0.83), max(0.55 * ring, 0.42 * lap));
	// a scalloped collar of foam where the water lands
	float bob = 0.5 + 0.5 * sin(TIME * 4.0 + floor(around * 2.0) * 1.9);
	float scallop = abs(sin(around * 7.0 + 0.35 * sin(TIME * 1.1)));
	float outer = 1.03 + 0.075 * scallop + 0.02 * bob;
	float foam = smoothstep(0.90, 0.90 + aa, r) * (1.0 - smoothstep(outer - aa, outer + aa, r));
	float halo = smoothstep(0.84, 0.86, r) * (1.0 - smoothstep(outer + 0.05, outer + 0.07 + aa, r));
	water = mix(water, vec3(0.40, 0.70, 0.76), 0.6 * halo);
	ALBEDO = mix(water, vec3(0.80, 0.90, 0.92), foam);
	EMISSION = vec3(0.86, 0.95, 1.0) * glint(UV * 1.7 + 0.3) * step(1.12, r);
	ROUGHNESS = 1.0;
}
