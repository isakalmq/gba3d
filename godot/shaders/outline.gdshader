// GBA-style outlines for the 3D layer: a screen-space pass on a full-screen quad (the
// Compatibility renderer has no compositor effects). It reads the depth buffer and the
// rendered colour and blends a dark line over the pixels on an object's border, so the line
// lies inside the nearer object as on the GBA's sprites. It draws only the line (alpha), so
// what transparent things drew (the rooms' floor shading) stays under it; the screen copy it
// reads is taken before them, which only matters for the colour edges. Three kinds of edge, each with its own switch:
//   silhouettes  the depth jumps away behind this pixel (an object against what's behind it)
//   creases      the surface bends (the depth's second difference), e.g. a box's edges
//   colours      the colour changes sharply (a drawer front, a book's cover against its pages)
// World3D sets width_px from the window size, so a line is about `width` GBA pixels wide.
shader_type spatial;
render_mode unshaded, depth_test_disabled, depth_draw_never, cull_disabled, shadows_disabled, fog_disabled;

uniform sampler2D screen_tex : hint_screen_texture, filter_nearest;
uniform sampler2D depth_tex : hint_depth_texture, filter_nearest;
uniform float width_px = 3.0;          // line width in screen pixels
uniform float silhouettes : hint_range(0.0, 1.0) = 1.0;
uniform float creases : hint_range(0.0, 1.0) = 1.0;
uniform float colours : hint_range(0.0, 1.0) = 0.0;
uniform float silhouette_gap = 0.02;   // depth jump, as a fraction of the distance, that counts
uniform float crease_bend = 0.0035;    // second difference of 1/depth, relative, that counts
uniform float colour_step = 0.22;      // luminance step that counts
uniform vec3 ink : source_color = vec3(0.16, 0.16, 0.22);   // the GBA's dark slate
uniform float ink_mix : hint_range(0.0, 1.0) = 0.4;         // ink vs a darkened shade of the object
uniform float strength : hint_range(0.0, 1.0) = 1.0;

vec3 to_linear(vec3 c) {
#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
	// this renderer's screen copy holds sRGB values
	return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c));
#else
	return c;
#endif
}

void vertex() {
	POSITION = vec4(VERTEX.xy, 0.0, 1.0);
}

float linear_depth(vec2 uv, mat4 inv_proj) {
	float d = texture(depth_tex, uv).r;
#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
	vec3 ndc = vec3(uv, d) * 2.0 - 1.0;
#else
	vec3 ndc = vec3(uv * 2.0 - 1.0, d);
#endif
	vec4 view = inv_proj * vec4(ndc, 1.0);
	return -view.z / view.w;
}

float lum(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }

void fragment() {
	vec2 px = 1.0 / VIEWPORT_SIZE;
	vec2 uv = SCREEN_UV;
	vec3 col = texture(screen_tex, uv).rgb;
	float dc = linear_depth(uv, INV_PROJECTION_MATRIX);
	float lc = lum(col);
	float edge = 0.0;
	// sample round a circle of the line's width (and half of it, so thick lines have no gaps)
	for (int ring = 1; ring <= 2; ring++) {
		float r = width_px * float(ring) * 0.5;
		for (int k = 0; k < 8; k++) {
			float a = float(k) * 0.785398;
			vec2 o = vec2(cos(a), sin(a)) * r * px;
			float dn = linear_depth(uv + o, INV_PROJECTION_MATRIX);
			// silhouette: what's beside this pixel is well behind it
			edge = max(edge, silhouettes * step(silhouette_gap * dc, dn - dc));
			// crease: 1/depth is linear across a flat surface; a bend breaks that
			if (k < 4) {
				float dm = linear_depth(uv - o, INV_PROJECTION_MATRIX);
				float bend = abs(1.0 / dn + 1.0 / dm - 2.0 / dc) * dc;
				// (not across a silhouette: that's the nearer object's line, and the floor beside it
				// would get one too)
				float jump = max(abs(dn - dc), abs(dm - dc));
				edge = max(edge, creases * step(crease_bend * max(r, 3.0), bend) * step(jump, silhouette_gap * dc));
			}
			// colour: a sharp step to something darker beside this pixel (so the line falls on
			// the lighter side once, not on both)
			float ln = lum(texture(screen_tex, uv + o).rgb);
			edge = max(edge, colours * step(colour_step, lc - ln));
		}
	}
	ALBEDO = mix(to_linear(col) * 0.3, ink, ink_mix);
	ALPHA = edge * strength;
}
