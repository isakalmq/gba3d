// A ripple on calm water where someone moved (Snapshot::marks), on a quad a little over a
// tile wide, drawn by WorldView3D. It shows the game's own pictures, blended from one to the
// next (the GBA's ripple doesn't spread out: it bubbles in place, a small ring growing to a
// tile's width and back twice, the second time ending on a faint wide ring). INSTANCE_CUSTOM:
// the picture, opacity, whether to keep to the water (1 on surfable water, whose coast the
// shore texture holds), and the next picture + 1 with how far toward it as the fraction.
// Where ripples overlap, the first drawn keeps the pixel (the stencil), so they don't brighten
// each other: WorldView3D draws the newest first.
shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled;
stencil_mode read, write, compare_not_equal, 2;

// The water's coast (WorldView3D gives these the water material's values, water.gdshader).
uniform sampler2D shore : filter_linear, repeat_disable;
uniform float reach;
uniform float inland;
uniform float samples_per_tile;
uniform float grid_offset;
uniform bool has_shore = false;

varying vec4 mark;
varying vec2 local;   // on the quad, -0.5 to 0.5: x east, y south
varying vec2 tile;    // where in the map (tiles)

const float QUAD_TILES = 1.25;   // WorldView3D's RippleTiles

void vertex() {
	mark = INSTANCE_CUSTOM;
	local = VERTEX.xz;
	tile = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xz;
}

float ring(float d, float r, float width) {
	return 1.0 - smoothstep(width * 0.5, width, abs(d - r));
}

// One of the GBA's pictures (16x16 pixels): rings 8, 12 and 14 pixels across, drawn 2
// pixels thick while small; the fourth has a small ring inside, the last is thin and faint.
// x: the outer ring's radius (tiles), y: its width, z: its strength, w: the inner ring's.
vec4 picture_ring(int picture) {
	if (picture == 0) return vec4(0.22, 0.065, 1.0, 0.0);
	if (picture == 1) return vec4(0.34, 0.06, 1.0, 0.0);
	if (picture == 2) return vec4(0.42, 0.045, 1.0, 0.0);
	if (picture == 3) return vec4(0.43, 0.045, 1.0, 0.8);
	return vec4(0.44, 0.035, 0.55, 0.0);
}

float rings(float d, vec4 r, float inner) {
	return max(r.z * ring(d, r.x, r.y), inner * ring(d, 0.16, 0.045));
}

void fragment() {
	float d = length(local) * QUAD_TILES;   // in tiles from the middle
	// blend each picture into the next: a growing ring grows smoothly; where the next is
	// smaller (the ring starting over) the big one fades as the small one comes; after the
	// last it fades away
	vec4 a = picture_ring(int(mark.x + 0.5));
	int next = int(floor(mark.w)) - 1;
	float t = smoothstep(0.0, 1.0, fract(mark.w));
	float m;
	if (next < 0) m = (1.0 - t) * rings(d, a, a.w);
	else {
		vec4 b = picture_ring(next);
		if (b.x >= a.x) m = rings(d, mix(a, b, t), mix(a.w, b.w, t));
		else m = max((1.0 - t) * rings(d, a, a.w), t * rings(d, b, b.w));
	}
	if (has_shore && mark.z > 0.5) {
		vec2 uv = ((tile + grid_offset) * samples_per_tile + 0.5) / vec2(textureSize(shore, 0));
		float coast = texture(shore, uv).r * (reach + inland) - inland;
		m *= smoothstep(0.1, 0.22, coast);   // stop short of the coast's foam
	}
	m *= mark.y;
	if (m < 0.03) discard;   // leave the stencil to the ripples under it
	ALBEDO = vec3(0.78, 0.9, 1.0);
	ALPHA = 0.25 * m;
}
