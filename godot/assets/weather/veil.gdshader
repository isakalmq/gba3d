// The dust of a sandstorm (WorldWeather): one thin veil over the whole picture, not sheets in the world, which
// would cut trees and houses in a hard line. Its gusts lie on the ground the camera looks at, so they pass
// over the map with the wind and stay with it when the camera moves.
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, depth_test_disabled, cull_disabled, shadows_disabled;

uniform vec3 focus;       // what the camera looks at
uniform vec2 wind;        // east and south, tiles a second
uniform vec3 colour;
uniform float opacity;
uniform float now;        // seconds

const float CLEAR = 1.5, FULL = 5.0;   // tiles from the player: where it starts to thicken, and is as thick as it gets

varying vec3 ray;

float random(vec2 p) {
	p = fract(p * vec2(123.34, 345.45));
	p += dot(p, p + 34.345);
	return fract(p.x * p.y);
}

float noise(vec2 p) {
	vec2 i = floor(p), f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(random(i), random(i + vec2(1.0, 0.0)), f.x),
			mix(random(i + vec2(0.0, 1.0)), random(i + vec2(1.0)), f.x), f.y);
}

void vertex() {
	vec2 corner = VERTEX.xy * 2.0;
	vec4 far = INV_PROJECTION_MATRIX * vec4(corner, 0.0, 1.0);
	ray = (INV_VIEW_MATRIX * vec4(far.xyz / far.w, 0.0)).xyz;
	POSITION = vec4(corner, 0.0, 1.0);
}

void fragment() {
	float down = min(ray.y, -0.05 * length(ray));
	vec2 at = CAMERA_POSITION_WORLD.xz + ray.xz * (focus.y - CAMERA_POSITION_WORLD.y) / down;
	vec2 along = normalize(wind);
	// gusts, long the way the wind blows
	vec2 p = vec2(dot(at, along) - now * length(wind) * 0.6, dot(at, vec2(-along.y, along.x)));
	float gust = 0.6 * noise(p * vec2(0.13, 0.42)) + 0.4 * noise(p * vec2(0.31, 1.1) + 17.3);
	float clear = smoothstep(CLEAR, FULL, distance(at, focus.xz));
	ALBEDO = colour;
	ALPHA = opacity * mix(0.35, 1.0, smoothstep(0.25, 0.75, gust)) * mix(0.25, 1.0, clear);
}
