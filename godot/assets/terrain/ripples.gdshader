// A ripple on calm water where someone moved (Snapshot::marks), on a quad a little over a
// tile wide, drawn by WorldView3D. It shows the game's own picture (the GBA's ripple doesn't
// spread out: it bubbles in place, a small ring growing to a tile's width and back twice, the
// second time ending on a faint wide ring). INSTANCE_CUSTOM: the picture, opacity, and
// whether to keep to the water (1 on surfable water, whose coast the shore texture holds).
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

void fragment() {
	float d = length(local) * QUAD_TILES;   // in tiles from the middle
	int picture = int(mark.x + 0.5);
	// the GBA's pictures (16x16 pixels): rings 8, 12 and 14 pixels across, drawn 2 pixels
	// thick while small; the fourth has a small ring inside, the last is thin and faint
	float m;
	if (picture == 0) m = ring(d, 0.22, 0.09);
	else if (picture == 1) m = ring(d, 0.34, 0.08);
	else if (picture == 2) m = ring(d, 0.42, 0.06);
	else if (picture == 3) m = max(ring(d, 0.43, 0.06), 0.8 * ring(d, 0.16, 0.06));
	else m = 0.55 * ring(d, 0.44, 0.045);
	if (has_shore && mark.z > 0.5) {
		vec2 uv = ((tile + grid_offset) * samples_per_tile + 0.5) / vec2(textureSize(shore, 0));
		float coast = texture(shore, uv).r * (reach + inland) - inland;
		m *= smoothstep(0.1, 0.22, coast);   // stop short of the coast's foam
	}
	m *= mark.y;
	if (m < 0.03) discard;   // leave the stencil to the ripples under it
	ALBEDO = vec3(0.86, 0.95, 1.0);
	ALPHA = 0.75 * m;
}
