// The swirls in a sandstorm (WorldWeather): whirls of grains low over the ground. Each instance is a grain, the
// first `grains` of them the first whirl's. A whirl turns, widens and drifts, fades away, and starts anew
// elsewhere; it has its place in the world, as streaks.gdshader's drops do.
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled;

uniform vec3 focus;       // what the camera looks at
uniform vec2 ground;      // the ground they are spread over: across, down the map
uniform int grains;
uniform float size;       // how far out the grains get, in tiles
uniform float seconds;    // how long a whirl lasts
uniform float spin;       // radians a second
uniform vec2 wind;        // east and south, tiles a second
uniform float streak;     // a grain's length, in tiles
uniform float half_width;
uniform vec3 colour;
uniform vec3 other_colour;   // two in three have this one
uniform float opacity;
uniform float now;        // seconds

const float ARMS = 2.0, TWIST = 4.2;   // the spirals the grains lie along, and how far those wind (radians)
const float HEIGHT = 1.1;              // of a whirl, in tiles

varying float strength;
varying flat vec3 tint;

float random(float n) {
	return fract(sin(n * 91.345) * 47453.5453);
}

void vertex() {
	float whirl = float(INSTANCE_ID / grains) + 1.0, i = float(INSTANCE_ID) + 1.0;
	float turns = now / seconds + random(whirl), cycle = floor(turns), age = turns - cycle;
	float seed = whirl + 17.0 * mod(cycle, 97.0);
	vec2 corner = focus.xz - 0.5 * ground;
	// where it is halfway through its life stays in view; only then does it wrap round
	vec2 middle = corner + mod(vec2(random(seed), random(seed + 0.37)) * ground - corner, ground);
	vec2 centre = middle + wind * (age - 0.5) * seconds;

	float out_to = sqrt(random(i + 0.2));   // of the whirl's size
	float radius = size * out_to * mix(0.5, 1.0, age);
	float angle = 6.283 * (floor(random(i + 0.7) * ARMS) / ARMS + random(seed + 0.5)) - TWIST * out_to
			+ 0.55 * (random(i + 0.9) - 0.5) + spin * age * seconds;
	vec3 at = vec3(centre.x + radius * cos(angle), focus.y + 0.2 + HEIGHT * random(i + 0.4) * out_to,
			centre.y + radius * sin(angle));
	vec3 along = vec3(-sin(angle), 0.0, cos(angle));
	vec3 across = normalize(cross(along, at - CAMERA_POSITION_WORLD));
	vec3 world = at + along * streak * (0.4 + 0.6 * out_to) * VERTEX.y + across * 2.0 * half_width * VERTEX.x;
	VERTEX = (VIEW_MATRIX * vec4(world, 1.0)).xyz;
	POSITION = PROJECTION_MATRIX * vec4(VERTEX, 1.0);
	strength = opacity * smoothstep(0.0, 0.2, age) * (1.0 - smoothstep(0.65, 1.0, age));
	tint = random(i + 0.61) < 0.35 ? colour : other_colour;
}

void fragment() {
	ALBEDO = tint;
	// thin towards its tail
	ALPHA = strength * smoothstep(0.0, 0.7, UV.y) * (1.0 - smoothstep(0.9, 1.0, UV.y));
}
