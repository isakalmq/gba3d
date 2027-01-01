// Flakes of ash sinking slowly through the air, or bubbles rising under water (WorldWeather), placed in the world as streaks.gdshader's
// are, each swaying on its own.
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled;

uniform vec3 focus;       // what the camera looks at
uniform vec3 box;         // its size: across, up, down the map
uniform vec3 fall;        // tiles a second
uniform float half_width; // in tiles
uniform vec3 colour;      // two in three have this one
uniform vec3 other_colour;
uniform float opacity;
uniform float hollow;     // 1 for bubbles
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
	vec3 at = vec3(random(i), random(i + 0.37), random(i + 0.71)) * box + fall * now * (0.7 + 0.6 * random(i + 0.9));
	float sway = now * (0.6 + 0.6 * random(i + 0.13)) + 6.283 * random(i + 0.53);
	at.xz += 0.22 * vec2(sin(sway), cos(sway * 0.7));
	vec3 corner = focus - vec3(0.5 * box.x, BELOW, 0.5 * box.z);
	vec3 in_box = mod(at - corner, box);
	at = corner + in_box;
	float size = half_width * 2.0 * (0.55 + 0.6 * random(i + 0.2));
	VERTEX = (VIEW_MATRIX * vec4(at, 1.0)).xyz + vec3(VERTEX.xy * size, 0.0);
	POSITION = PROJECTION_MATRIX * vec4(VERTEX, 1.0);
	// not right before the camera, and coming and going softly at the top and bottom
	float away = length(at - CAMERA_POSITION_WORLD) / length(focus - CAMERA_POSITION_WORLD);
	float up = in_box.y / box.y;
	strength = opacity * smoothstep(0.35, 0.7, away) * smoothstep(0.0, 0.1, up) * (1.0 - smoothstep(0.9, 1.0, up));
}

void fragment() {
	ALBEDO = tint;
	float out_to = length(UV - 0.5);
	float disc = 1.0 - smoothstep(0.3, 0.5, out_to);
	// a thin skin, with the light caught at its top left
	float bubble = smoothstep(0.3, 0.4, out_to) * (1.0 - smoothstep(0.42, 0.5, out_to))
			+ 0.9 * (1.0 - smoothstep(0.05, 0.12, length(UV - vec2(0.36, 0.34)))) + 0.12 * disc;
	ALPHA = strength * mix(disc, min(bubble, 1.0), hollow);
}
