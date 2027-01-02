// A generated character's paint (tools/blender/characters): the look of the material CharacterModel
// gives them, with their baked contact shade in the vertex colours, and lifted in the water's
// reflection like every other person (paint_person.gdshader).
shader_type spatial;
render_mode cull_disabled, diffuse_lambert_wrap, specular_schlick_ggx;

#include "res://assets/lighting/reflection.gdshaderinc"

uniform vec3 pigment : source_color = vec3(1.0);
uniform sampler2D paint_map : source_color, hint_default_white, filter_linear_mipmap, repeat_enable;
uniform float surface_roughness = 1.0;
uniform float rim = 0.0;
uniform float rim_tint = 0.5;
// How much higher a person stands in the reflection's pass (WorldPeople's ReflectionLift).
uniform float reflection_lift = 0.0;
// How far across the face's atlas the drawn expression is (CharacterModel), and whether the eyes are
// left out, for the lids drawn on the face to show.
uniform float expression = 0.0;
uniform bool hidden = false;

void vertex() {
	if (reflection_lift != 0.0 && reflection_pass(CAMERA_VISIBLE_LAYERS)) {
		VERTEX += inverse(mat3(MODEL_MATRIX)) * vec3(0.0, reflection_lift, 0.0);
	}
	if (hidden) VERTEX = vec3(0.0);
}

void fragment() {
	// the vertex colours are sRGB, which is what Compatibility shades in
	ALBEDO = pigment * texture(paint_map, UV + vec2(expression, 0.0)).rgb * COLOR.rgb;
	ROUGHNESS = surface_roughness;
	RIM = rim;
	RIM_TINT = rim_tint;
}
