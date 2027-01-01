// Draws originals with the page's own decoder, for the tests: node draw.mjs ROM PLACES, where PLACES is
// the catalogue's "rom". Reads requests from stdin, [["sprite", gfx, direction] or ["map", layout, x, y, w, h]],
// and answers [[width, height, RGBA in base64]].
import { readFileSync } from "node:fs";
import { Rom } from "./web/rom.js";

const bytes = readFileSync(process.argv[2]);
const rom = new Rom(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength), JSON.parse(process.argv[3]));
const pictures = JSON.parse(readFileSync(0)).map(([kind, ...how]) => {
	const { width, height, data } = kind === "map" ? rom.map(...how) : rom.sprite(...how)[0].picture;
	return [width, height, Buffer.from(data.buffer).toString("base64")];
});
process.stdout.write(JSON.stringify(pictures));
