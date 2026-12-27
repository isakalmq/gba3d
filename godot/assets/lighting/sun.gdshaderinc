// The same broad steps of light on painted surfaces, terrain and props. Keep
// a little continuous falloff for bevels and for the normal maps on the floor.
// A shader of water defines WATER_DRY as how much of the pixel is land (0-1): no shadows fall on the
// water itself, as the game keeps it clear.
void light() {
	float facing = dot(NORMAL, LIGHT);
	float mid = smoothstep(-0.15, 0.26, facing);
	float bright = smoothstep(0.52, 0.80, facing);
	float diffuse = 0.44 * mid + 0.32 * bright + 0.24 * max(facing, 0.0);
	float lit = ATTENUATION;
#ifdef WATER_DRY
	if (LIGHT_IS_DIRECTIONAL) lit = mix(1.0, lit, WATER_DRY);
#endif
	vec3 sun = LIGHT_COLOR * lit / PI;
	DIFFUSE_LIGHT += sun * diffuse;
	// A trace of cool sky in the shadows also reaches dark, saturated pigments.
	float shade = 1.0 - diffuse * lit;
#ifdef TERRAIN_DAYLIGHT
	shade *= daylight;
#endif
	SPECULAR_LIGHT += vec3(0.021, 0.017, 0.055) * LIGHT_COLOR / PI * shade;

#ifdef PAINT
	// A soft glint only on polished surfaces. Avoid sharp white points that
	// flicker at gameplay scale, especially on the many small roof tiles.
	float gloss = 1.0 - smoothstep(0.22, 0.54, ROUGHNESS);
	float shine = smoothstep(0.93, 0.995, dot(NORMAL, normalize(LIGHT + VIEW)));
	SPECULAR_LIGHT += sun * gloss * (0.085 * shine + 0.018 * bright);

	// A broad sky reflection across polished vertical panes.
	float grazing = 1.0 - smoothstep(0.28, 0.70, dot(NORMAL, VIEW));
	SPECULAR_LIGHT += sun * gloss * grazing * vec3(0.09, 0.16, 0.22);

	// Restrict the warm edge to grazing angles, mostly on the lit side.
	float rim = 1.0 - smoothstep(0.04, 0.49, dot(NORMAL, VIEW));
	SPECULAR_LIGHT += sun * rim_strength * rim * (0.40 + 0.60 * mid);
#endif
}
