// Footprints and tire tracks pressed into sand (Snapshot::marks), one 1x1 quad per tile,
// drawn by WorldView3D. INSTANCE_CUSTOM: kind (0 footprints, 1 deep footprints, 2 tire
// tracks), shape (footprints: the way the walker went, as the game's DIR_SOUTH 1 .. DIR_EAST 4;
// tire tracks: the tile edges joined, north 1, south 2, west 4, east 8), opacity.
// Multiplication darkens whatever ground lies under the mark, lit or in shadow. Where marks
// overlap (a track ridden twice, footprints over tire tracks) the first one drawn keeps the
// pixel (the stencil), so they don't darken each other: WorldView3D draws the newest first.
shader_type spatial;
render_mode unshaded, blend_mul, depth_draw_never, cull_disabled, shadows_disabled;
stencil_mode read, write, compare_not_equal, 1;

varying vec4 mark;
varying vec2 local;   // on the quad, -0.5 to 0.5: x east, y south

void vertex() {
	mark = INSTANCE_CUSTOM;
	local = VERTEX.xz;
}

// A soft shoe print around c (forward along +y), len long and wid wide.
float shoe(vec2 q, vec2 c, float len, float wid) {
	vec2 d = (q - c) / vec2(wid, len);
	// a little narrower at the heel
	d.x *= 1.0 + 0.35 * clamp(-d.y, 0.0, 1.0);
	return 1.0 - smoothstep(0.7, 1.0, length(d));
}

float footprints(vec2 p, int dir, bool deep) {
	// p: tile-centred, x east, y south. q: x to the walker's right, y the way they went.
	vec2 f = dir == 1 ? vec2(0.0, 1.0) : dir == 3 ? vec2(-1.0, 0.0) : dir == 4 ? vec2(1.0, 0.0) : vec2(0.0, -1.0);
	vec2 r = vec2(-f.y, f.x);
	vec2 q = vec2(dot(p, r), dot(p, f));
	float len = deep ? 0.18 : 0.15, wid = deep ? 0.09 : 0.07;
	// a left and a right step, staggered as the game's sprite has them
	return max(shoe(q, vec2(-0.1, -0.16), len, wid), shoe(q, vec2(0.1, 0.17), len, wid));
}

float tire_track(vec2 p, int edges) {
	float d;
	if (edges == 3) d = abs(p.x);
	else if (edges == 12) d = abs(p.y);
	else {
		// a quarter circle round the corner the two edges share
		vec2 c = vec2((edges & 8) != 0 ? 0.5 : -0.5, (edges & 2) != 0 ? 0.5 : -0.5);
		d = abs(length(p - c) - 0.5);
	}
	return 1.0 - smoothstep(0.03, 0.055, d);
}

void fragment() {
	vec2 p = local;
	int kind = int(mark.x + 0.5);
	int shape = int(mark.y + 0.5);
	float m = kind == 2 ? tire_track(p, shape) : footprints(p, shape, kind == 1);
	if (m * mark.z < 0.03) discard;   // leave the stencil to the marks under it
	float strength = kind == 1 ? 1.2 : 1.0;   // deep sand takes deeper prints
	ALBEDO = vec3(1.0) - vec3(0.42, 0.47, 0.55) * strength * m * mark.z;
}
