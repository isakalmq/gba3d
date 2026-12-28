// Compatibility shades in sRGB. Match the imported material and texture.
uniform vec3 pigment = vec3(1.0);
uniform sampler2D paint_map : source_color, hint_default_white, filter_linear_mipmap;
uniform sampler2D relief : hint_normal, filter_linear_mipmap;
uniform float relief_scale = 0.0;
uniform float surface_roughness = 1.0;
uniform float rim_strength = 0.0;

// Shared across the surfaces of a mesh. The default disables the gradient
// on characters and small props so it never moves with an animation.
uniform vec2 height_range = vec2(0.0);
varying float elevation;

#ifdef FINISH
#include "res://assets/lighting/finishes.gdshaderinc"
varying vec3 world_at;
#endif

#ifdef GLASS
#include "res://assets/lighting/glass.gdshaderinc"
varying vec3 pane_at;
varying flat vec3 pane_model; // the origin of the model it is part of
uniform vec3 glow = vec3(0.0); // light from inside, behind the glass
#endif

#ifdef PERSON
#include "res://assets/lighting/reflection.gdshaderinc"
// How much higher a person stands in the reflection's pass (WorldPeople's ReflectionLift).
uniform float reflection_lift = 0.0;
#endif

#ifdef ROCK
// The colours of a cliff's style, from its creases to the light on its top. The kit's own shades
// only say how light the rock is (tools/blender/overworld/ledges.py, ROCK_SHADES).
uniform vec3 rock_dark : source_color;
uniform vec3 rock_light : source_color;
const vec2 KIT_SHADES = vec2(0.33, 0.83); // the brightness of its darkest and lightest

vec3 rock_colour(vec3 kit) {
	float shade = dot(kit, vec3(0.299, 0.587, 0.114));
	return mix(rock_dark, rock_light, smoothstep(KIT_SHADES.x, KIT_SHADES.y, shade));
}
#endif

#ifdef SWAY
// The steps of the game's own animation: where the plant's top stands in each, in tiles from
// upright, to the east and down the screen (emerald::Sway).
uniform vec2 sway_steps[32];
uniform int sway_count = 1;
uniform float sway_seconds = 1.0; // a step's length
uniform vec2 sway_range = vec2(0.0, 1.0); // the heights its lean grows between, from none to whole

// The lean `at` steps into the animation, easing from one step to the next.
vec2 sway(float at) {
	int step = int(floor(at));
	vec2 now = sway_steps[(step % sway_count + sway_count) % sway_count];
	vec2 next = sway_steps[((step + 1) % sway_count + sway_count) % sway_count];
	return mix(now, next, smoothstep(0.0, 1.0, fract(at)));
}
#endif

void vertex() {
	elevation = (VERTEX.y - height_range.x) * height_range.y;
#ifdef FINISH
	world_at = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
#endif
#ifdef GLASS
	pane_at = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	pane_model = MODEL_MATRIX[3].xyz;
#endif
#ifdef PERSON
	if (reflection_lift != 0.0 && reflection_pass(CAMERA_VISIBLE_LAYERS)) {
		VERTEX += inverse(mat3(MODEL_MATRIX)) * vec3(0.0, reflection_lift, 0.0);
	}
#endif
#ifdef SWAY
	float bend = smoothstep(sway_range.x, sway_range.y, VERTEX.y);
	// All lean the same way in the world, however each one is turned. Down the screen is
	// towards the camera, and a stem that leans also dips.
	vec2 lean = sway(TIME / sway_seconds - INSTANCE_CUSTOM.x) * vec2(1.0, 1.15) * bend;
	float dip = dot(lean, lean) / max(VERTEX.y, 0.1);
	VERTEX += inverse(mat3(MODEL_MATRIX)) * vec3(lean.x, -dip, lean.y);
#endif
}

void fragment() {
#ifdef FINISH
	// a cell of the palette is one colour from top to bottom, and wood's V is its grain
	ALBEDO = pigment * texture(paint_map, vec2(UV.x, 0.5)).rgb;
	vec3 world_normal = normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz);
	ALBEDO = finish(ALBEDO, UV, world_at, world_normal);
#ifdef STONE
	NORMAL = normalize((VIEW_MATRIX * vec4(stone_normal(world_at, world_normal, length(fwidth(world_at))), 0.0)).xyz);
#endif
#else
	ALBEDO = pigment * texture(paint_map, UV).rgb;
#endif
#ifdef ROCK
	ALBEDO = pigment * rock_colour(texture(paint_map, UV).rgb);
#endif
	if (height_range.y > 0.0) {
		float sky = smoothstep(0.05, 0.95, elevation);
		ALBEDO *= mix(vec3(0.88, 0.89, 0.945), vec3(1.055, 1.045, 1.02), sky);
	}
	// Roll off the very lightest paint before the sun washes out the detail.
	ALBEDO -= 0.43 * max(ALBEDO - vec3(0.65), vec3(0.0));
#ifdef GLASS
	mat3 to_world = mat3(INV_VIEW_MATRIX);
	float mirrored = GLASS_MIRRORS * glass_reflection(
			pane_at, pane_model, normalize(to_world * NORMAL), normalize(to_world * VIEW));
	ALBEDO = mix(ALBEDO, SKY, mirrored);
	EMISSION = glow * (1.0 - mirrored);
#endif
	ROUGHNESS = surface_roughness;
	if (relief_scale > 0.0) {
		NORMAL_MAP = texture(relief, UV).rgb;
		NORMAL_MAP_DEPTH = relief_scale;
	}
}

#define PAINT
#include "res://assets/lighting/sun.gdshaderinc"
