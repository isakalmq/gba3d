// What a puddle looks like, for the shader of its water in the ground (puddle_ground.gdshader) and
// for the one without any ground to lie in (puddle.gdshader). Its bank is drawn here, not modelled:
// a mesh is one flat tile of it.

#include "res://assets/terrain/noise.gdshaderinc"
#include "res://assets/terrain/clouds.gdshaderinc"

const float CORNER = 0.68;       // the radius of a puddle's corners, in tiles
const float INSET = 0.118;       // how far inside its tiles the water ends, on the whole
const vec2 SIDES[4] = vec2[](vec2(-1.0, 0.0), vec2(1.0, 0.0), vec2(0.0, -1.0), vec2(0.0, 1.0));

// The tile's place in its puddle: which sides and corners have more of the puddle behind them.
// The west, east, north and south side, and north-west, north-east, south-west and south-east.
struct Around {
	bvec4 sides;
	bvec4 corners;
};

// The mesh's UV counts two to a piece, from the north-west one, so that no two pieces' meet
// (tools/blender/overworld/ground_patches.py).
vec2 piece_of(vec2 uv) {
	return floor((uv + 0.5) * 0.5);
}

// Where in its tile a point of the piece is, from the middle: x east and y south.
vec2 place_in_tile(vec2 uv) {
	return uv - 2.0 * piece_of(uv) - 0.5;
}

// What the piece itself says of the tiles around it.
Around around_piece(vec2 uv) {
	vec2 piece = piece_of(uv);
	bvec4 sides = bvec4(piece.x > 0.5, piece.x < 1.5, piece.y > 0.5, piece.y < 1.5);
	return Around(sides, bvec4(sides.x && sides.z, sides.y && sides.z, sides.x && sides.w, sides.y && sides.w));
}

// How far inside the puddle's outline `p` is, in tiles (negative outside): the tiles' squares with their
// corners rounded off, and sharp where two patches overlap at a corner. Right up to a tile away.
float inside_outline(vec2 p, Around near) {
	vec4 side = 0.5 - vec4(-p.x, p.x, -p.y, p.y);
	// beside a dry tile's corner the puddle may go on
	vec4 past = -side;
	vec4 own = side;
	own.x = max(own.x, max(near.corners.x ? past.z : -1.0, near.corners.z ? past.w : -1.0));
	own.y = max(own.y, max(near.corners.y ? past.z : -1.0, near.corners.w ? past.w : -1.0));
	own.z = max(own.z, max(near.corners.x ? past.x : -1.0, near.corners.y ? past.y : -1.0));
	own.w = max(own.w, max(near.corners.z ? past.x : -1.0, near.corners.w ? past.y : -1.0));
	float d = 1.0;
	for (int i = 0; i < 4; i++) {
		int a = i & 1, b = 2 + (i >> 1);
		if (near.sides[a] && near.sides[b]) {
			if (near.corners[i]) continue;
			vec2 q = vec2(side[a], side[b]);
			d = min(d, length(max(q, 0.0)) + min(max(q.x, q.y), 0.0));
		} else if (near.sides[a]) {
			d = min(d, own[b]);
		} else if (near.sides[b]) {
			d = min(d, own[a]);
		} else {
			vec2 q = CORNER - vec2(own[a], own[b]);
			d = min(d, CORNER - length(max(q, 0.0)) - min(max(q.x, q.y), 0.0));
		}
	}
	return d;
}

// How far the bank strays at a place in the connected world, in tiles: no two puddles end alike.
float stray(vec2 at) {
	return 0.11 * (vnoise(vec3(at * 1.7, 6.3)) - 0.5) + 0.045 * (vnoise(vec3(at * 5.3, 2.9)) - 0.5);
}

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

// The water, `shore` tiles in from its edge: clear at the rim, so the soil under it shows, and deeper and
// bluer further in. It mirrors a mild sky, and the grass of the bank behind it, `behind` tiles up from here.
vec3 still_water(vec2 at, vec2 place, float shore, float behind) {
	float drift = TIME * 0.05;
	// turned a little, so that no patch lies square to the tiles
	vec2 flow = vec2(at.x + 0.45 * at.y, at.y - 0.45 * at.x);
	float ripple = vnoise(vec3(flow * vec2(4.1, 10.0) + vec2(-2.0 * drift, 3.1 * drift), 2.0 * drift)) - 0.5;
	float swell = fbm(vec3(flow * vec2(1.0, 1.7) + vec2(drift, -0.6 * drift) + 0.16 * ripple, 0.4 * drift));
	float bed = vnoise(vec3(at * 3.1, 21.0));
	float depth = max(shore, 0.0) + 0.07 * (bed - 0.5) * smoothstep(0.0, 0.1, shore);
	vec3 water = mix(vec3(0.25, 0.47, 0.57), vec3(0.20, 0.445, 0.635), smoothstep(0.08, 0.5, depth));
	water = mix(water, vec3(0.40, 0.61, 0.735), 0.5 * smoothstep(0.46, 0.66, swell + 0.06 * ripple));
	water += vec3(0.045, 0.05, 0.05) * ripple;
	float lawn = 1.0 - smoothstep(-0.07, 0.05, behind + 0.07 * ripple);
	water = mix(water, vec3(0.14, 0.33, 0.22) * (1.0 + 0.5 * ripple), 0.55 * lawn);
	vec4 sky = mirrored_clouds(place + vec2(0.012 * sin(place.y * 5.0 + TIME * 1.1), 0.0));
	water = mix(water, sky.rgb, sky.a * (1.0 - lawn));
	vec3 under = wet_soil(at, 0.1) * (0.9 + 0.5 * bed);
	water = mix(under, water, 1.0 - exp(-10.0 * depth - 0.12));
	// here and there the rim catches the sky
	float gleam = (1.0 - smoothstep(0.004, 0.02, abs(shore - 0.014))) * smoothstep(0.5, 0.8, vnoise(vec3(at * 3.3, 15.0)));
	return mix(water, vec3(0.55, 0.72, 0.78), 0.28 * gleam);
}
