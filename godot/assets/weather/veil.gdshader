// The dust of a sandstorm, or fog (WorldWeather): one thin veil over the whole picture, not sheets in the world, which
// would cut trees and houses in a hard line. Its banks lie on the ground the camera looks at, so they pass
// over the map with the wind and stay with it when the camera moves.
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, depth_test_disabled, cull_disabled, shadows_disabled;

uniform vec3 focus;       // what the camera looks at
uniform vec2 wind;        // east and south, tiles a second
uniform vec2 bank;        // how long and how broad a bank is, in tiles
uniform float between;    // how much there is between the banks
uniform float near;       // and round the player
uniform vec2 reach;       // tiles from the player: where it starts to thicken, and is as thick as it gets
uniform float lift;       // how high over the ground a second layer floats, in tiles
uniform vec3 colour;
uniform float opacity;
uniform float now;        // seconds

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

// The point of a level `up` over the ground that this pixel looks at.
vec2 level(vec3 eye, vec3 way, float up) {
	float down = min(way.y, -0.05 * length(way));
	return eye.xz + way.xz * (focus.y + up - eye.y) / down;
}

void fragment() {
	vec2 at = level(CAMERA_POSITION_WORLD, ray, 0.0), above = level(CAMERA_POSITION_WORLD, ray, lift);
	vec2 along = normalize(wind), across = vec2(-along.y, along.x);
	float gone = now * length(wind);
	// banks, long the way the wind blows
	float thick = 0.6 * noise(vec2(dot(at, along) - gone, dot(at, across)) / bank)
			+ 0.4 * noise(vec2(dot(above, along) - gone * 1.25, dot(above, across)) / (bank * 0.4) + 17.3);
	float clear = smoothstep(reach.x, reach.y, distance(at, focus.xz));
	ALBEDO = colour;
	ALPHA = opacity * mix(between, 1.0, smoothstep(0.25, 0.75, thick)) * mix(near, 1.0, clear);
}
