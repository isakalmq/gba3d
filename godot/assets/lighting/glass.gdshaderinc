// What glass mirrors: a sky with a broad and a narrow bright patch, slanting, over and over. It
// hangs at a distance, so it moves with the eye: a pane is crossed by a patch or has none
// depending on where it is seen from, and no two windows show the same.
const float SKY_AWAY = 1.6;  // tiles from the pane; further away it slides faster when the player runs
const float SKY_EVERY = 3.1; // tiles from one pair of patches to the next
const vec3 SKY = vec3(0.86, 0.95, 1.0);
const float GLASS_MIRRORS = 0.22; // how strongly a pane shows it; more draws the eye from the game

// How much of the sky's light the glass at `at` shows, 0 to 1. All in world space; `to_eye` and
// `normal` have length 1. `model` is the origin of the model it is part of: places are measured from
// there, since round a curved pane `side` turns, and the further off what it is measured from, the
// more patches a small turn would run through.
float glass_reflection(vec3 at, vec3 model, vec3 normal, vec3 to_eye) {
	vec3 side = abs(normal.y) > 0.9 ? vec3(1.0, 0.0, 0.0) : normalize(vec3(normal.z, 0.0, -normal.x));
	vec3 up = cross(normal, side);
	vec3 mirrored = reflect(-to_eye, normal);
	vec3 sky = at - model + mirrored / max(dot(mirrored, normal), 0.2) * SKY_AWAY;
	float start = model.x * 0.8 - model.y * 0.6; // another for each house
	float slant = (start + dot(sky, side) * 0.8 - dot(sky, up) * 0.6) / SKY_EVERY;
	float cycle = fract(slant) * SKY_EVERY;
	float broad = 1.0 - smoothstep(0.15, 0.62, abs(cycle - 0.9));
	float narrow = 1.0 - smoothstep(0.02, 0.20, abs(cycle - 1.75));
	return max(broad, 0.6 * narrow);
}
