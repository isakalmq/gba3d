// The brown bank along water that is cut into the ground: ponds, some rivers, and on over
// the edge of a waterfall.

#include "res://assets/terrain/noise.gdshaderinc"

// A continuous cut through the turf. Shallow variations in the exposed
// soil stay fixed while the water moves. Wet earth darkens at the waterline.
// `pos` is where it is in the connected world, and `edge` how far it is from the ground, in tiles.
vec3 cut_bank(vec3 surface, vec2 pos, float edge, float aa, float amount) {
	float cut = vnoise(vec3(pos * 3.2, 1.7));
	float grain = vnoise(vec3(pos * 8.5, 2.4));
	float width = 0.175 + 0.07 * cut + 0.024 * (grain - 0.5);
	float face = edge / width;
	float streak = 0.18 * (cut - 0.5) + 0.09 * (grain - 0.5);
	vec3 soil = mix(vec3(0.475, 0.319, 0.242), vec3(0.269, 0.163, 0.146),
	                smoothstep(0.08, 0.95, face + streak));
	soil *= 0.82 + 0.18 * smoothstep(0.0, 0.20, face) + streak;
	vec3 bank = mix(soil, surface, smoothstep(width - aa, width + aa, edge));
	return mix(surface, bank, amount);
}
