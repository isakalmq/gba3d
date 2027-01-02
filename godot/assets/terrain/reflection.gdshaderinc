// The people mirrored in still water, for the shaders of the water that mirrors them: the picture
// WorldReflection draws, seen left to right reversed and transparent where no one is. It is of the water at
// reflection_height. reflecting is 0 while no such water is in view.
uniform sampler2D reflection : source_color, filter_linear, repeat_disable;
uniform float reflecting = 0.0;
uniform float reflection_height = -1e6;

// The surface with the people in front, at `pos` in the connected world and `height`. `amount` (0-1) is how
// well it mirrors, and `water` its own colour.
vec3 mirrored_people(vec3 surface, vec3 water, vec2 screen, vec2 pos, float height, float amount, float wave) {
	float mirrored = reflecting * amount * (1.0 - smoothstep(0.02, 0.08, abs(height - reflection_height)));
	if (mirrored <= 0.0) return surface;
	vec2 at = vec2(1.0 - screen.x, screen.y);
	at.x += 0.003 * sin(pos.y * 9.0 + TIME * 1.3) + 0.0015 * wave;
	vec4 image = textureLod(reflection, at, 0.0);
	vec3 tinted = mix(image.rgb, image.rgb * vec3(0.55, 0.8, 1.05) + water * 0.25, 0.35);
	return mix(surface, tinted, image.a * mirrored * 0.75);
}
