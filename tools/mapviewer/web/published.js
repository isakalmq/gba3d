// A map page of the public site (published.py): reads what belongs to the game from the visitor's own ROM,
// with the model viewer's decoder, and then starts viewer.js. Without a ROM the page has the 3D renders.
import { Rom } from "../rom.js";
import { findRom, keepRom } from "../rom_store.js";

const M = window.MAP, game = window.SITE.published;

function pictureUrl({ width, height, data }) {
	const canvas = Object.assign(document.createElement("canvas"), { width, height });
	canvas.getContext("2d").putImageData(new ImageData(data, width, height), 0, 0);
	return new Promise((done) => canvas.toBlob((blob) => done(URL.createObjectURL(blob))));
}

async function fill(rom) {
	const { blocks, attribute } = rom.layout(M.layout);
	M.metatile = blocks.map((b) => b & 0x3ff);
	M.collision = blocks.map((b) => (b >> 10) & 3);
	M.elevation = blocks.map((b) => b >> 12);
	M.behavior = M.metatile.map((id) => attribute(id) & 0xff);
	const used = new Map();
	for (const id of M.metatile) used.set(id, (used.get(id) ?? 0) + 1);
	const { ids, cols } = M.sheet;
	M.sheet.behavior = ids.map((id) => attribute(id) & 0xff);
	M.sheet.layerType = ids.map((id) => attribute(id) >> 12);
	M.sheet.used = ids.map((id) => used.get(id) ?? 0);
	[M.image, M.sheet.image] = await Promise.all([pictureUrl(rom.map(M.layout, 0, 0, M.w, M.h)), pictureUrl(rom.sheet(M.layout, ids, cols))]);
}

/** Nothing of the original: viewer.js then only has the 3D mode. */
function without() {
	const none = new Array(M.w * M.h).fill(0);
	Object.assign(M, { metatile: none, collision: none, elevation: none, behavior: none, image: "", noRom: true });
	const empty = M.sheet.ids.map(() => 0);
	Object.assign(M.sheet, { behavior: empty, layerType: empty, used: empty, image: "" });
}

/** The line in the sidebar that asks for the ROM (viewer.js makes room for it). */
window.askForRom = (place) => {
	place.innerHTML = `<p>Choose your Pokémon Emerald (US) ROM to see the original map and its layers. It stays in this browser.</p>
		<label class="file">Choose ROM<input type="file" accept=".gba" hidden></label>`;
	const [says, input] = [place.querySelector("p"), place.querySelector("input")];
	input.onchange = async () => {
		const buffer = await input.files[0]?.arrayBuffer();
		if (!buffer) return;
		const problem = Rom.problem(buffer, game);
		if (problem) return void (says.textContent = problem);
		if (await keepRom(buffer)) location.reload();
		else says.textContent = "This browser didn't keep the ROM, so the page can't use it.";
	};
};

const found = await findRom((buffer) => !Rom.problem(buffer, game));
if (found) await fill(new Rom(found, game));
else without();
document.body.append(Object.assign(document.createElement("script"), { src: "../viewer.js" }));
