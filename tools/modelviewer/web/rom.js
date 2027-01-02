// The game's own pictures, drawn from a ROM: a sprite by its graphics id, and a piece of a map.
// The structures are pokeemerald's (include/global.fieldmap.h, gflib/sprite.h). No DOM here: every
// picture is {width, height, data} with RGBA bytes, as an ImageData has.

const BASE = 0x08000000;
const TILE = 8, TILE_BYTES = 32;
const METATILE = 16;
const PRIMARY_METATILES = 512, PRIMARY_TILES = 512, PRIMARY_PALETTES = 6;
const MAP_OFFSET = 7; // the border block repeats from the corner of the game's buffer
// ANIM_STD_FACE_* and ANIM_STD_GO_*: the order of every object event's animations
const DIRECTIONS = { south: 0, north: 1, west: 2, east: 3 };
const WALK = 4;
// OAM sizes in tiles, by shape (square, wide, tall) and size
const OAM = [
	[[1, 1], [2, 2], [4, 4], [8, 8]],
	[[2, 1], [4, 1], [4, 2], [8, 4]],
	[[1, 2], [1, 4], [2, 4], [4, 8]],
];

const picture = (width, height) => ({ width, height, data: new Uint8ClampedArray(width * height * 4) });

export class Rom {
	/** `places`: the catalogue's "rom": the game's code and the addresses of its tables. */
	constructor(buffer, places) {
		this.bytes = new Uint8Array(buffer);
		this.view = new DataView(buffer);
		this.places = places;
		this.tilesets = new Map();
		this.palettes = null;
	}

	/** What is wrong with a file as a ROM of this game, or nothing. */
	static problem(buffer, places) {
		if (buffer.byteLength < 0x1000000) return "That file is too small to be the game's ROM.";
		const code = String.fromCharCode(...new Uint8Array(buffer, 0xac, 4));
		return code === places.code ? null : `That ROM is ${code}, and the viewer needs ${places.code} (Pokémon Emerald, US).`;
	}

	u8(a) { return this.bytes[a - BASE]; }
	u16(a) { return this.view.getUint16(a - BASE, true); }
	u32(a) { return this.view.getUint32(a - BASE, true); }
	s8(a) { return this.view.getInt8(a - BASE); }
	s16(a) { return this.view.getInt16(a - BASE, true); }
	holds(a) { return a >= BASE && a < BASE + this.bytes.length; }

	palette(address, colours) {
		const out = new Uint8Array(colours * 3);
		for (let i = 0; i < colours; i++) {
			const c = this.u16(address + 2 * i);
			for (let k = 0; k < 3; k++) out[3 * i + k] = Math.floor((((c >> (5 * k)) & 31) * 255) / 31);
		}
		return out;
	}

	/** Draws a tile of 4-bit pixels at (x, y) of a picture. Colour 0 is see-through. */
	tile(to, x, y, pixels, at, palette, row, flipX, flipY) {
		for (let j = 0; j < TILE; j++)
			for (let i = 0; i < TILE; i++) {
				const byte = pixels[at + j * 4 + (i >> 1)];
				const colour = i & 1 ? byte >> 4 : byte & 15;
				const px = x + (flipX ? 7 - i : i), py = y + (flipY ? 7 - j : j);
				if (!colour || px < 0 || py < 0 || px >= to.width || py >= to.height) continue;
				const o = 4 * (py * to.width + px), c = 3 * (16 * row + colour);
				to.data.set([palette[c], palette[c + 1], palette[c + 2], 255], o);
			}
	}

	// -- sprites --

	spritePalette(tag) {
		if (!this.palettes) {
			this.palettes = new Map();
			for (let at = this.places.palettes; this.holds(this.u32(at)); at += 8)
				this.palettes.set(this.u16(at + 4), this.palette(this.u32(at), 16));
		}
		return this.palettes.get(tag) ?? this.palettes.values().next().value;
	}

	/** The pictures of a sprite facing a way, standing or walking: [{picture, frames}], `frames` at 60 a
	 *  second. A plant's own ("sprite" in the catalogue) says which animation, pictures and palette. */
	sprite(gfx, direction = "south", walking = false, own = {}) {
		const info = this.u32(this.places.sprites + 4 * gfx);
		const anims = this.u32(info + 0x18);
		const inanimate = this.u8(info + 0x0c) & 0x40; // it has the one animation
		const anim = this.u32(anims + 4 * (own.anim ?? (inanimate ? 0 : DIRECTIONS[direction] + (walking ? WALK : 0))));
		const out = [];
		// AnimCmd: a frame, or a negative number for a jump or the end
		for (let at = this.holds(anim) ? anim : this.u32(anims); out.length < 16 && this.s16(at) >= 0; at += 4) {
			const bits = this.u16(at + 2);
			const drawn = this.frame(info, this.s16(at), !!(bits & 0x40), !!(bits & 0x80), own);
			out.push({ picture: drawn, frames: bits & 0x3f || 1 });
		}
		return out;
	}

	frame(info, index, flipX, flipY, own) {
		const width = this.s16(info + 8), height = this.s16(info + 10);
		const out = picture(width, height);
		const pixels = this.bytes.subarray(this.u32((own.images ?? this.u32(info + 0x1c)) + 8 * index) - BASE);
		const palette = this.spritePalette(own.palette ?? this.u16(info + 2));
		for (const part of this.parts(info, width, height))
			for (let j = 0; j < part.h; j++)
				for (let i = 0; i < part.w; i++) {
					const x = part.x + TILE * i, y = part.y + TILE * j;
					this.tile(out, flipX ? width - TILE - x : x, flipY ? height - TILE - y : y, pixels,
						TILE_BYTES * (part.first + j * part.w + i), palette, 0, flipX, flipY);
				}
		return out;
	}

	/** The rectangles of tiles a sprite is put together from, in tiles, at pixels from its corner. */
	parts(info, width, height) {
		const oam = this.u32(info + 0x10);
		const [w, h] = OAM[this.u16(oam) >> 14][this.u16(oam + 2) >> 14];
		if (w * TILE === width && h * TILE === height) return [{ x: 0, y: 0, w, h, first: 0 }];
		// SubspriteTable: how many, then the address of them. The first entry of most is empty.
		const tables = this.u32(info + 0x14);
		for (let t = 0; this.holds(tables) && t < 6; t++) {
			const count = this.u8(tables + 8 * t), list = this.u32(tables + 8 * t + 4);
			if (!count || !this.holds(list)) continue;
			return Array.from({ length: count }, (_, i) => {
				const at = list + 4 * i, bits = this.u16(at + 2);
				const [pw, ph] = OAM[bits & 3][(bits >> 2) & 3];
				return { x: this.s8(at) + width / 2, y: this.s8(at + 1) + height / 2, w: pw, h: ph, first: (bits >> 4) & 0x3ff };
			});
		}
		return [{ x: 0, y: 0, w: width / TILE, h: height / TILE, first: 0 }];
	}

	// -- maps --

	lz77(address) {
		const out = new Uint8Array(this.u32(address) >>> 8);
		let from = address - BASE + 4, to = 0;
		while (to < out.length)
			for (let bit = 7, flags = this.bytes[from++]; bit >= 0 && to < out.length; bit--) {
				if (!((flags >> bit) & 1)) {
					out[to++] = this.bytes[from++];
					continue;
				}
				const a = this.bytes[from++], b = this.bytes[from++];
				for (let n = (a >> 4) + 3, back = (((a & 15) << 8) | b) + 1; n > 0 && to < out.length; n--, to++) out[to] = out[to - back];
			}
		return out;
	}

	tileset(address) {
		if (!this.tilesets.has(address)) {
			const tiles = this.u32(address + 4);
			this.tilesets.set(address, {
				tiles: this.u8(address) ? this.lz77(tiles) : this.bytes.subarray(tiles - BASE, tiles - BASE + PRIMARY_TILES * TILE_BYTES),
				palettes: this.palette(this.u32(address + 8), 256),
				metatiles: this.u32(address + 12),
			});
		}
		return this.tilesets.get(address);
	}

	/** The whole map whose MapLayout is at `layout`, and what its two tilesets say about their metatiles:
	 *  the blocks (metatile, collision and elevation) row by row, and an attribute by metatile id. */
	layout(layout) {
		const width = this.u32(layout), height = this.u32(layout + 4), blocks = this.u32(layout + 12);
		const tables = [16, 20].map((at) => this.u32(this.u32(layout + at) + 16));
		return {
			blocks: Array.from({ length: width * height }, (_, i) => this.u16(blocks + 2 * i)),
			attribute: (id) => this.u16(id < PRIMARY_METATILES ? tables[0] + 2 * id : tables[1] + 2 * (id - PRIMARY_METATILES)),
		};
	}

	/** Metatiles of a map's tilesets side by side, `columns` in a row. */
	sheet(layout, ids, columns) {
		const out = picture(columns * METATILE, Math.ceil(ids.length / columns) * METATILE);
		const sets = [this.tileset(this.u32(layout + 16)), this.tileset(this.u32(layout + 20))];
		const back = sets[0].palettes;
		ids.forEach((id, i) => {
			const x = (i % columns) * METATILE, y = Math.floor(i / columns) * METATILE;
			for (let p = 0; p < METATILE * METATILE; p++)
				out.data.set([back[0], back[1], back[2], 255], 4 * ((y + (p >> 4)) * out.width + x + (p & 15)));
			this.metatile(out, x, y, id, sets);
		});
		return out;
	}

	/** The map whose MapLayout is at `layout`, from tile (x, y), w x h tiles; the border past its edges. */
	map(layout, x, y, w, h) {
		const out = picture(w * METATILE, h * METATILE);
		const width = this.u32(layout), height = this.u32(layout + 4);
		const border = this.u32(layout + 8), blocks = this.u32(layout + 12);
		const sets = [this.tileset(this.u32(layout + 16)), this.tileset(this.u32(layout + 20))];
		const back = sets[0].palettes;
		for (let i = 0; i < out.data.length; i += 4) out.data.set([back[0], back[1], back[2], 255], i);
		for (let j = 0; j < h; j++)
			for (let i = 0; i < w; i++) {
				const mx = x + i, my = y + j;
				const inside = mx >= 0 && my >= 0 && mx < width && my < height;
				const at = inside ? blocks + 2 * (my * width + mx) : border + 2 * (((mx + MAP_OFFSET) & 1) + 2 * ((my + MAP_OFFSET) & 1));
				this.metatile(out, i * METATILE, j * METATILE, this.u16(at) & 0x3ff, sets);
			}
		return out;
	}

	metatile(to, x, y, id, sets) {
		const second = id >= PRIMARY_METATILES;
		const entries = sets[+second].metatiles + 16 * (second ? id - PRIMARY_METATILES : id);
		for (let k = 0; k < 8; k++) {
			const entry = this.u16(entries + 2 * k);
			const tile = entry & 0x3ff, row = entry >> 12;
			const from = tile < PRIMARY_TILES ? sets[0] : sets[1];
			this.tile(to, x + TILE * (k & 1), y + TILE * ((k >> 1) & 1), from.tiles, TILE_BYTES * (tile % PRIMARY_TILES),
				(row < PRIMARY_PALETTES ? sets[0] : sets[1]).palettes, row, !!(entry & 0x400), !!(entry & 0x800));
		}
	}
}
