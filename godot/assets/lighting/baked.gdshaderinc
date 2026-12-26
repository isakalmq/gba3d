// The paint of a sunlit room (WorldLighting::bake): its light was worked out in Blender
// (tools/blender/interior/room.py, bake_light) and is only multiplied here. The sun of the
// scene adds nothing but the shadows of the people, whom the bake doesn't know.
uniform vec3 pigment = vec3(1.0); // linear, as the surface shows in full light
// sRGB, decoded here: the Compatibility renderer hands a material's textures over as they are
uniform sampler2D paint_map : hint_default_white, filter_linear_mipmap_anisotropic;
uniform vec3 glow = vec3(0.0); // light of its own: a window pane
uniform sampler2D glow_map : hint_default_white, filter_linear_mipmap;
uniform float surface_roughness = 1.0;
uniform float metal = 0.0;
uniform bool glass = false; // a pane or a screen: it mirrors the sky (glass.gdshaderinc)
#include "res://assets/lighting/glass.gdshaderinc"

// The room's light, stored as the square root of light / light_range, and this piece's place in
// it (x, y, width, height).
uniform sampler2D light_map : hint_default_white, filter_linear, repeat_disable;
uniform vec4 light_place = vec4(0.0, 0.0, 1.0, 1.0);
uniform float light_range = 1.0;

varying vec2 light_uv;
varying vec3 seen;
varying vec3 pane_at;
varying flat vec3 pane_model; // the origin of the model it is part of

void vertex() {
	light_uv = light_place.xy + UV2 * light_place.zw;
	pane_at = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	pane_model = MODEL_MATRIX[3].xyz;
}

vec3 to_linear(vec3 c) {
	return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c));
}

// The colour that Godot's filmic tone mapping (Environment.TONE_MAPPER_FILMIC, exposure and
// white 1) turns into `c`: what the bake and the paint make is already what should be seen.
vec3 before_tonemap(vec3 c) {
	const float A = 0.88, B = 0.6, C = 0.1, D = 0.2, E0 = 0.01, F = 0.3;
	const float WHITE = (A + C * B + D * E0) / (A + B + D * F) - E0 / F;
	vec3 g = c * WHITE + E0 / F;
	vec3 a = A * (1.0 - g), b = B * (C - g), k = D * (E0 - g * F);
	return (sqrt(max(b * b - 4.0 * a * k, vec3(0.0))) - b) / (2.0 * a);
}

void fragment() {
	vec3 light = texture(light_map, light_uv).rgb;
	light *= light * light_range;
	vec3 colour = pigment * to_linear(texture(paint_map, UV).rgb) * light;

	// Polished surfaces mirror a soft room: brighter towards the windows (north) and overhead.
	// Rounded edges catch it, which draws the thin highlights along the furniture.
	float gloss = 1.0 - smoothstep(0.15, 0.6, surface_roughness);
	vec3 mirrored = (INV_VIEW_MATRIX * vec4(reflect(-VIEW, NORMAL), 0.0)).xyz;
	float window = smoothstep(0.25, 0.95, dot(mirrored, normalize(vec3(-0.15, 0.75, -0.65))));
	float grazing = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 3.0);
	vec3 room = light * (0.25 + 0.9 * window * window);
	vec3 tint = mix(vec3(1.0), pigment, metal);
	colour += tint * room * gloss * (0.05 + 0.16 * metal + 0.25 * grazing);

	if (glass) {
		mat3 to_world = mat3(INV_VIEW_MATRIX);
		float sky = glass_reflection(
			pane_at, pane_model, normalize(to_world * NORMAL), normalize(to_world * VIEW));
		// a dark corner of the room doesn't darken what the pane mirrors as much as its paint
		colour = mix(colour, to_linear(SKY) * mix(vec3(0.5), light, 0.6), GLASS_MIRRORS * sky);
	}

	colour += glow * to_linear(texture(glow_map, UV).rgb);
	// Bright patches roll off towards white instead of clipping.
	const float KNEE = 0.8;
	vec3 over = max(colour - KNEE, vec3(0.0));
	seen = min(colour, vec3(KNEE)) + (1.0 - KNEE) * (1.0 - exp(-over / (1.0 - KNEE)));
	ALBEDO = vec3(1.0);
}

void light() {
	// a person's shadow: what the sun leaves is warm, as the rest of the room's shade is
	vec3 shade = mix(vec3(0.50, 0.42, 0.40), vec3(1.0), ATTENUATION);
	DIFFUSE_LIGHT += before_tonemap(seen * shade);
}
