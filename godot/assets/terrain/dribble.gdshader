// Water dribbling down something: a model's material named `water_dribble` (WorldLighting).
// Single drops, each with a thin wet trail on the stone behind it. UV.x counts the places they
// run round the bowl (DRIPS) and UV.y is the time a drop takes to get there, in seconds; UV2.x
// is 1 on the stone and 0 in the air below it (tools/blender/overworld/rustboro_fountain.py).
shader_type spatial;
render_mode cull_disabled, depth_draw_never;

#include "res://assets/lighting/sun.gdshaderinc"
#include "res://assets/terrain/dribble.gdshaderinc"

void fragment() {
	float place = floor(UV.x);
	float across = abs(fract(UV.x) - 0.5 - drip_offset(place));
	float behind = drip_age(place, TIME) - UV.y;   // seconds since the drop passed
	float aa = fwidth(UV.x);
	// a drop, round in front and drawn out behind
	float along = behind / (behind > 0.0 ? 0.17 : 0.07);
	float bead = length(vec2(across / 0.13, along));
	float soft = max(aa / 0.13, 0.05);   // not the bead's own change, which jumps between places
	float drop = 1.0 - smoothstep(1.0 - soft, 1.0 + soft, bead);
	float trail = step(0.0, behind) * (1.0 - smoothstep(0.3, 1.5, behind)) * UV2.x;
	trail *= 1.0 - smoothstep(0.075, 0.075 + aa, across);
	ALBEDO = mix(vec3(0.40, 0.54, 0.57), vec3(0.80, 0.87, 0.89), drop);
	ALPHA = max(0.95 * drop, 0.6 * trail);
	// lit from above whichever way the surface faces: water shines through
	NORMAL = normalize(mat3(VIEW_MATRIX) * vec3(0.0, 1.0, 0.35));
	ROUGHNESS = 1.0;
}
