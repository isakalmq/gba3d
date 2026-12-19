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

#ifdef PERSON
#include "res://assets/lighting/reflection.gdshaderinc"
// How much higher a person stands in the reflection's pass (WorldView3D's ReflectionLift).
uniform float reflection_lift = 0.0;
#endif

void vertex() {
	elevation = (VERTEX.y - height_range.x) * height_range.y;
#ifdef PERSON
	if (reflection_lift != 0.0 && reflection_pass(CAMERA_VISIBLE_LAYERS)) {
		VERTEX += inverse(mat3(MODEL_MATRIX)) * vec3(0.0, reflection_lift, 0.0);
	}
#endif
}

void fragment() {
	ALBEDO = pigment * texture(paint_map, UV).rgb;
	if (height_range.y > 0.0) {
		float sky = smoothstep(0.05, 0.95, elevation);
		ALBEDO *= mix(vec3(0.88, 0.89, 0.945), vec3(1.055, 1.045, 1.02), sky);
	}
	// Roll off the very lightest paint before the sun washes out the detail.
	ALBEDO -= 0.43 * max(ALBEDO - vec3(0.65), vec3(0.0));
	ROUGHNESS = surface_roughness;
	if (relief_scale > 0.0) {
		NORMAL_MAP = texture(relief, UV).rgb;
		NORMAL_MAP_DEPTH = relief_scale;
	}
}

#define PAINT
#include "res://assets/lighting/sun.gdshaderinc"
