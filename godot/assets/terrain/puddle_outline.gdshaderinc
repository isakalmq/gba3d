// Where a puddle's water ends, for what draws it (puddle.gdshaderinc) and for the rings on it
// (rings_on_water.gdshaderinc).

#ifndef PUDDLE_OUTLINE
#define PUDDLE_OUTLINE

#include "res://assets/terrain/noise.gdshaderinc"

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

#endif
