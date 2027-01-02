// What a puddle looks like, for the shader of its water in the ground (puddle_ground.gdshader) and
// for the one without any ground to lie in (puddle.gdshader). Its bank is drawn here, not modelled:
// a mesh is one flat tile of it.

#include "res://assets/terrain/puddle_outline.gdshaderinc"
#include "res://assets/terrain/clouds.gdshaderinc"

// How wide a strip of wet soil the water leaves bare.
float soil_width(vec2 at) {
	return 0.03 + 0.07 * smoothstep(0.25, 0.8, vnoise(vec3(at * 2.3, 11.0)));
}

// The wet soil `shore` tiles in from the waterline (negative outside it).
vec3 wet_soil(vec2 at, float shore) {
	float grain = vnoise(vec3(at * 13.0, 3.1)) - 0.5;
	float clod = vnoise(vec3(at * 31.0, 8.3)) - 0.5;
	vec3 soil = mix(vec3(0.43, 0.325, 0.225), vec3(0.28, 0.205, 0.145), smoothstep(-0.10, 0.01, shore + 0.03 * grain));
	return soil * (1.0 + 0.35 * grain + 0.3 * clod);
}

// The water, `shore` tiles in from its edge: deeper and bluer further in, and mirroring the grass of the bank
// behind it, `behind` tiles up from here. `place` is where it is on the map.
vec3 still_water(vec2 at, vec2 place, float shore, float behind) {
	float drift = TIME * 0.05;
	// turned a little, so that no ripple lies square to the tiles
	vec2 flow = vec2(at.x + 0.45 * at.y, at.y - 0.45 * at.x);
	float ripple = vnoise(vec3(flow * vec2(4.1, 10.0) + vec2(-2.0 * drift, 3.1 * drift), 2.0 * drift)) - 0.5;
	vec3 water = mix(vec3(0.25, 0.47, 0.57), vec3(0.20, 0.445, 0.635), smoothstep(0.08, 0.5, shore));
	water += vec3(0.045, 0.05, 0.05) * ripple;
	float lawn = 1.0 - smoothstep(-0.07, 0.05, behind + 0.07 * ripple);
	water = mix(water, vec3(0.14, 0.33, 0.22) * (1.0 + 0.5 * ripple), 0.55 * lawn);
	vec4 sky = mirrored_clouds(place + vec2(0.012 * sin(place.y * 5.0 + TIME * 1.1), 0.0));
	return mix(water, sky.rgb, sky.a * (1.0 - lawn));
}

// What is seen through the water: it is clear at the rim, so the soil under it shows.
vec3 over_bed(vec3 water, vec2 at, float shore) {
	float bed = vnoise(vec3(at * 3.1, 21.0));
	float depth = max(shore, 0.0) + 0.07 * (bed - 0.5) * smoothstep(0.0, 0.1, shore);
	vec3 under = wet_soil(at, 0.1) * (0.9 + 0.5 * bed);
	water = mix(under, water, 1.0 - exp(-10.0 * depth - 0.12));
	// here and there the rim catches the sky
	float gleam = (1.0 - smoothstep(0.004, 0.02, abs(shore - 0.014))) * smoothstep(0.5, 0.8, vnoise(vec3(at * 3.3, 15.0)));
	return mix(water, vec3(0.55, 0.72, 0.78), 0.28 * gleam);
}
