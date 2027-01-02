// Draws originals with the page's own decoder, for the tests: node draw.mjs ROM PLACES, where PLACES is
// the catalogue's "rom". Reads requests from stdin, [["sprite", gfx, direction] or ["map", layout, x, y, w, h]
// or ["sheet", layout, ids, columns]], and answers [[width, height, RGBA in base64]]; ["layout", layout, ids] answers
// [blocks, those metatiles' attributes].
import { readFileSync } from "node:fs";
import { Rom } from "./web/rom.js";

const bytes = readFileSync(process.argv[2]);
const rom = new Rom(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength), JSON.parse(process.argv[3]));
const pictures = JSON.parse(readFileSync(0)).map(([kind, ...how]) => {
	if (kind === "layout") {
		const { blocks, attribute } = rom.layout(how[0]);
		return [blocks, how[1].map(attribute)];
	}
	const { width, height, data } = kind === "sprite" ? rom.sprite(...how)[0].picture : rom[kind](...how);
	return [width, height, Buffer.from(data.buffer).toString("base64")];
});
process.stdout.write(JSON.stringify(pictures));
