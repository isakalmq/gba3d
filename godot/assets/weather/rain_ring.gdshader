// The ring a raindrop makes on water or in a puddle (WorldWeather), and nowhere else: a flat quad a tile
// wide. INSTANCE_CUSTOM: when it landed, which water to keep to (1 for surfable
// water, 0 for a puddle, as in ripples.gdshader), and its size.
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled;

uniform float now;      // seconds
uniform float life;     // how long a ring lasts
uniform float opacity;

#include "res://assets/terrain/rings_on_water.gdshaderinc"

varying vec3 mark;
varying float age;
varying vec2 local;
varying vec2 tile;

void vertex() {
	mark = INSTANCE_CUSTOM.xyz;
	age = (now - mark.x) / life;
	local = VERTEX.xz;
	tile = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xz;
	if (age < 0.0 || age >= 1.0) VERTEX = vec3(0.0);
}

void fragment() {
	float d = length(local);
	float radius = mark.z * mix(0.06, 0.30, sqrt(clamp(age, 0.0, 1.0)));
	float m = 1.0 - smoothstep(0.012, 0.035, abs(d - radius));
	m *= 1.0 - smoothstep(0.35, 1.0, age);
	m *= on_water(tile, mark.y > 0.5);
	ALBEDO = vec3(0.86, 0.94, 1.0);
	ALPHA = opacity * m;
}
