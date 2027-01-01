// What flies through the air in streaks (WorldWeather): rain, and a sandstorm's grains. A batch, each an
// instance, in a box round what the camera looks at. A drop has its place in the world and comes round again at the box's other side, so
// they stand still over the map when the camera moves.
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled;

uniform vec3 focus;       // what the camera looks at
uniform vec3 box;         // its size: across, up, down the map
uniform vec3 fall;        // tiles a second
uniform float streak;     // a streak's length, in tiles
uniform float half_width; // in tiles
uniform vec3 colour;      // two in three have this one
uniform vec3 other_colour;
uniform float opacity;
uniform float now;        // seconds

const float BELOW = 1.5;   // how far under the focus the box starts, for lower ground

varying float strength;
varying flat vec3 tint;

float random(float n) {
	return fract(sin(n * 91.345) * 47453.5453);
}

void vertex() {
	float i = float(INSTANCE_ID) + 1.0;
	tint = random(i + 0.61) < 0.67 ? colour : other_colour;
	vec3 at = vec3(random(i), random(i + 0.37), random(i + 0.71)) * box + fall * now * (0.9 + 0.2 * random(i + 0.9));
	vec3 corner = focus - vec3(0.5 * box.x, BELOW, 0.5 * box.z);
	at = corner + mod(at - corner, box);
	vec3 along = normalize(fall);
	vec3 across = normalize(cross(along, at - CAMERA_POSITION_WORLD));
	vec3 world = at + along * streak * VERTEX.y + across * 2.0 * half_width * VERTEX.x;
	VERTEX = (VIEW_MATRIX * vec4(world, 1.0)).xyz;
	POSITION = PROJECTION_MATRIX * vec4(VERTEX, 1.0);
	// not right before the camera, where a drop would be a bar across the picture
	float away = length(at - CAMERA_POSITION_WORLD) / length(focus - CAMERA_POSITION_WORLD);
	strength = opacity * (0.7 + 0.3 * random(i + 0.2)) * smoothstep(0.35, 0.7, away);
}

void fragment() {
	ALBEDO = tint;
	// thin towards its tail
	ALPHA = strength * smoothstep(0.0, 0.8, UV.y) * (1.0 - smoothstep(0.92, 1.0, UV.y));
}
