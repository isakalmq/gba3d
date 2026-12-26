// The last of a pool before it goes over a waterfall: a model's material named `water_fall_pool`
// (WorldLighting). A thin sheet over the pool's own water that fades in towards the edge, so that the
// pool's colours turn into the fall's (waterfall.gdshader). UV.x is 1 and how far the point is from the
// pool's bank, in tiles, and UV.y 0 where the sheet starts to 1 at the edge
// (tools/blender/overworld/waterfall.py).
shader_type spatial;
render_mode depth_draw_never;

#include "res://assets/lighting/sun.gdshaderinc"
#include "res://assets/terrain/waterfall.gdshaderinc"

varying vec3 world;

void vertex() {
	world = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	// it pulls out in uneven streaks
	float streak = vnoise(vec3(world.x * 5.0, 0.0, world.z * 0.9 - TIME * 0.6)) - 0.5;
	ALBEDO = pool_bank(POOL, world.xz, UV.x - 1.0, 0.0);
	ALPHA = smoothstep(0.0, 1.0, UV.y + 0.35 * streak * (1.0 - UV.y) * smoothstep(0.0, 0.3, UV.y));
	ROUGHNESS = 1.0;
}
