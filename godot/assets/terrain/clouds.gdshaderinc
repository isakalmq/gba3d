// The clouds the game mirrors in still water in some weather (Snapshot::clouds, WorldClouds), for
// the shaders of that water. Drawn after the game's picture of them, a 4 by 4 tile square with a
// large, a middling and a small cloud: upside down, as in a mirror, with the flat, darker base up
// and pale puffs hanging from it.

// One in each column: the middle of its square on the map, and how strongly it shows (0 for none).
global uniform mat4 clouds;
global uniform vec2 cloud_repeat;   // it comes round again this many tiles across and down

const vec3 CLOUD = vec3(0.36, 0.67, 0.83), CLOUD_BASE = vec3(0.25, 0.56, 0.79), CLOUD_PALE = vec3(0.54, 0.79, 0.88);

// The puffs, in 16ths of a tile from the square's corner: the middle, the size, and how pale the
// side towards the light is. A later one lies in front.
const vec4 PUFFS[16] = vec4[](
	vec4(20.0, 34.0, 10.0, 0.0), vec4(36.0, 33.0, 10.5, 0.0), vec4(47.0, 34.5, 8.5, 0.75),
	vec4(56.0, 32.5, 3.6, 0.0), vec4(8.5, 36.0, 8.5, 1.0), vec4(24.0, 44.0, 9.0, 0.0),
	vec4(47.0, 51.0, 6.5, 0.9), vec4(12.0, 51.5, 9.5, 1.0), vec4(35.5, 52.0, 12.0, 1.0),
	vec4(45.0, 8.0, 9.5, 0.0), vec4(54.5, 6.0, 6.5, 0.6), vec4(37.0, 10.0, 7.0, 1.0),
	vec4(38.5, 15.5, 4.8, 0.8), vec4(47.5, 14.0, 6.3, 1.0),
	vec4(15.5, 16.8, 3.0, 0.0), vec4(12.0, 17.2, 3.5, 1.0));

// The smaller of two distances, rounded where they meet.
float cloud_join(float a, float b, float k) {
	float h = max(k - abs(a - b), 0.0) / k;
	return min(a, b) - h * h * k * 0.25;
}

// One of the three: puffs first to last, and where its base lies and how deep that is.
void draw_cloud(vec2 p, int first, int last, float top, float depth, float aa, inout vec3 colour, inout float cover) {
	float d = 99.0, pale = 0.0;
	for (int i = first; i <= last; i++) {
		vec4 puff = PUFFS[i];
		float own = length(p - puff.xy) - puff.z;
		float inside = clamp(-2.0 * own, 0.0, 1.0);
		float lit = clamp((length(p - puff.xy - puff.z * vec2(0.30, -0.36)) - puff.z) * 0.9, 0.0, 1.0);
		pale = mix(pale, puff.w * lit, inside);
		d = cloud_join(d, own, 3.0);
	}
	float base = top + 0.7 * sin(p.x * 0.33);
	d = -cloud_join(-d, p.y - base, 4.0);
	float shade = clamp((base + depth + 0.8 * sin(p.x * 0.5) - p.y) * 0.8, 0.0, 1.0);
	float own_cover = 1.0 - smoothstep(-aa, aa, d);
	colour = mix(colour, mix(mix(CLOUD, CLOUD_PALE, pale), CLOUD_BASE, shade), own_cover);
	cover = max(cover, own_cover);
}

// What the clouds colour the water at a place on the map, and in alpha how much.
vec4 mirrored_clouds(vec2 place) {
	float aa = max(16.0 * max(fwidth(place.x), fwidth(place.y)), 0.5);
	vec4 seen = vec4(0.0);
	for (int i = 0; i < 4; i++) {
		if (clouds[i].z <= 0.0) continue;
		vec2 from = place - clouds[i].xy;
		from -= cloud_repeat * round(from / cloud_repeat);
		if (max(abs(from.x), abs(from.y)) > 2.1) continue;
		vec2 p = from * 16.0 + 32.0;
		vec3 colour = CLOUD;
		float cover = 0.0;
		draw_cloud(p, 0, 8, 25.0, 5.0, aa, colour, cover);
		draw_cloud(p, 9, 13, 1.5, 3.0, aa, colour, cover);
		draw_cloud(p, 14, 15, 13.0, 1.0, aa, colour, cover);
		cover *= clouds[i].z;
		seen = vec4(mix(seen.rgb, colour, cover / max(cover + seen.a * (1.0 - cover), 0.001)), cover + seen.a * (1.0 - cover));
	}
	return seen;
}
