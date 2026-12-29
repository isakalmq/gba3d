// Falling rain (WorldWeather): a batch of streaks, each an instance, in a box round what the camera
// looks at. A drop has its place in the world and comes round again at the box's other side, so
// the rain stands still over the map when the camera moves.
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled;

uniform vec3 focus;       // what the camera looks at
uniform vec3 box;         // its size: across, up, down the map
uniform vec3 fall;        // tiles a second
uniform float streak;     // a streak's length, in tiles
uniform float opacity;
uniform float now;        // seconds

const float HALF_WIDTH = 0.02;
const float BELOW = 1.5;   // how far under the focus the box starts, for lower ground

varying float strength;

float random(float n) {
	return fract(sin(n * 91.345) * 47453.5453);
}

void vertex() {
	float i = float(INSTANCE_ID) + 1.0;
	vec3 at = vec3(random(i), random(i + 0.37), random(i + 0.71)) * box + fall * now * (0.9 + 0.2 * random(i + 0.9));
	vec3 corner = focus - vec3(0.5 * box.x, BELOW, 0.5 * box.z);
	at = corner + mod(at - corner, box);
	vec3 along = normalize(fall);
	vec3 across = normalize(cross(along, at - CAMERA_POSITION_WORLD));
	vec3 world = at + along * streak * VERTEX.y + across * 2.0 * HALF_WIDTH * VERTEX.x;
	VERTEX = (VIEW_MATRIX * vec4(world, 1.0)).xyz;
	POSITION = PROJECTION_MATRIX * vec4(VERTEX, 1.0);
	// not right before the camera, where a drop would be a bar across the picture
	float away = length(at - CAMERA_POSITION_WORLD) / length(focus - CAMERA_POSITION_WORLD);
	strength = opacity * (0.7 + 0.3 * random(i + 0.2)) * smoothstep(0.35, 0.7, away);
}

void fragment() {
	ALBEDO = vec3(0.80, 0.90, 1.0);
	// thin towards its tail
	ALPHA = strength * smoothstep(0.0, 0.8, UV.y) * (1.0 - smoothstep(0.92, 1.0, UV.y));
}
