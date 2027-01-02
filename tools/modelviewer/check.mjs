// Opens the built viewer in a headless Chrome and fails when something doesn't work there: a model that
// doesn't load or draw, a shader of the game the page can't translate, the ROM picker, the comments, or the
// map tool when it is built (alone with --only-maps).
//   node tools/modelviewer/check.mjs ROM [SITE] [--only-maps]      (make viewer-check; CHROME=path names the browser)
import { existsSync, readFileSync } from "node:fs";
import { createServer } from "node:http";
import { extname, join, normalize } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const onlyMaps = process.argv.includes("--only-maps");
const [rom, folder] = process.argv.slice(2).filter((a) => a !== "--only-maps");
const site = folder ?? fileURLToPath(new URL("../../build/viewer", import.meta.url));
const PAGES = 3; // side by side
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".avif": "image/avif", ".json": "application/json" };
const problems = [];

const server = createServer((request, answer) => {
	const file = join(site, normalize(decodeURIComponent(request.url.split("?")[0])).replace(/\/$/, "/index.html"));
	if (!existsSync(file)) return void answer.writeHead(404).end(); // the ROM too: it is picked below
	answer.writeHead(200, { "content-type": TYPES[extname(file)] ?? "application/octet-stream" }).end(readFileSync(file));
});
await new Promise((ready) => server.listen(0, "127.0.0.1", ready));
const address = `http://127.0.0.1:${server.address().port}/`;

const chrome = [process.env.CHROME, "/opt/pw-browsers/chromium", "/usr/bin/google-chrome"].find((p) => p && existsSync(p));
const browser = await chromium.launch({ executablePath: chrome, args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });

async function open() {
	const page = await (await browser.newContext({ viewport: { width: 1100, height: 900 } })).newPage();
	page.on("pageerror", (e) => problems.push(`the page: ${e.message}`));
	page.on("console", (m) => m.type() === "error" && !/404/.test(m.text()) && problems.push(`console: ${m.text().slice(0, 1500)}`));
	await page.goto(address);
	await page.waitForFunction(() => window.viewer);
	return page;
}

/** Draws every `PAGES`th thing from the `first`, the models of each. */
async function everyModel(first) {
	const page = await open();
	return page.evaluate(async ([first, step]) => {
		const { stage, site } = window.viewer;
		const canvas = Object.assign(document.createElement("canvas"), { width: 48, height: 48 });
		const bad = [];
		const seen = new Set();
		for (let i = first; i < site.items.length; i += step)
			for (const variant of site.items[i].variants) {
				const key = JSON.stringify([variant.model, variant.mesh, variant.pieces]);
				if (seen.has(key)) continue;
				seen.add(key);
				try {
					// without the ground, so that what is there is the model, and at two times, since steam comes and goes
					stage.ground.visible = false;
					const model = await stage.model(site.items[i], variant);
					let covered = 0;
					for (const seconds of [0, 0.5]) {
						stage.draw(model, canvas, { tiles: false, seconds });
						const { data } = canvas.getContext("2d").getImageData(0, 0, 48, 48);
						for (let p = 3; p < data.length; p += 4) if (data[p]) covered++;
					}
					if (covered < 20) bad.push(`${site.items[i].id}, ${variant.label}: nothing to see`);
				} catch (error) {
					bad.push(`${site.items[i].id}, ${variant.label}: ${error.message}`);
				}
			}
		return { drawn: seen.size, bad };
	}, [first, PAGES]);
}

/** Picks the ROM, turns a model round, comments on two and exports them. */
async function visit() {
	const page = await open();
	const expect = (right, what) => right || problems.push(what);
	await page.setInputFiles("#rom-file", { name: "note.gba", mimeType: "application/octet-stream", buffer: Buffer.from("no") });
	await page.waitForFunction(() => /too small/.test(document.querySelector("#rom-says").textContent));
	await page.setInputFiles("#rom-file", rom);
	await page.waitForFunction(() => document.querySelectorAll(".original canvas").length > 100);
	await page.waitForFunction(() => new Promise((done) => {
		const request = indexedDB.open("gba3d-model-viewer");
		request.onsuccess = () => {
			const count = request.result.transaction("files").objectStore("files").count();
			count.onsuccess = () => (request.result.close(), done(count.result === 1));
		};
	}), null, { polling: 200 });
	await page.reload(); // it kept the ROM
	await page.waitForFunction(() => window.viewer && document.querySelectorAll(".original canvas").length > 100);

	for (const [id, text] of [["NURSE", "Her cap is too small"], ["pokemon_center", "The roof is too red"]]) {
		await page.goto(`${address}#${id}`);
		await page.waitForFunction(() => window.viewer.state.model);
		const box = await page.locator("#view").boundingBox();
		await page.mouse.move(box.x + 200, box.y + 200);
		await page.mouse.down();
		await page.mouse.move(box.x + 100, box.y + 200, { steps: 4 });
		await page.mouse.up();
		expect((await page.evaluate(() => window.viewer.state.yaw)) === 50, `${id} doesn't turn when dragged`);
		await page.fill("#comment", text);
		await page.click("#write button");
	}
	await page.click("#back");
	await page.click("#comments");
	const report = await page.inputValue("#export-text");
	for (const part of ["## Nurse", "Her cap is too small (seen from 50° round", "## Pokémon Center", "The roof is too red"])
		expect(report.includes(part), `the export lacks “${part}”`);
	expect(report.indexOf("## Nurse") < report.indexOf("## Pokémon Center"), "the export isn't sorted by use");
}

/** A map's page without a ROM, then with it: the 3D render, and the original with its layers beside it. */
async function visitMap() {
	if (!existsSync(join(site, "maps/maps.js"))) return onlyMaps ? problems.push("no map pages (make viewer-maps)") : console.log("viewer: no map pages to try (make viewer-maps)");
	const page = await open();
	const expect = (right, what) => right || problems.push(`the map page: ${what}`);
	const shows = () => page.evaluate(() => {
		const canvas = document.querySelector("#cv");
		if (!canvas.width || !canvas.height) return [0, document.querySelector("#r3d img")?.naturalWidth ?? 0];
		const { data } = canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height);
		const colours = new Set();
		for (let p = 0; p < data.length; p += 40) colours.add((data[p] << 16) | (data[p + 1] << 8) | data[p + 2]);
		return [colours.size, document.querySelector("#r3d img")?.naturalWidth ?? 0];
	});
	await page.goto(`${address}maps/maps/0_10.html`);
	await page.waitForFunction(() => document.querySelector("#r3d img")?.complete);
	expect((await shows())[1] > 0, "no 3D render without a ROM");
	expect((await page.locator("button[data-mode]").count()) === 1, "more than the 3D without a ROM");
	await page.setInputFiles("#askrom input", rom);
	await page.waitForFunction(() => document.querySelectorAll("button[data-mode]").length === 6 && document.querySelector("#r3d img")?.complete);
	await page.waitForTimeout(500);
	const [plain, render] = await shows();
	expect(plain > 20 && render > 0, `the original or the render is missing beside the other (${plain} colours)`);
	for (const layer of await page.locator("input[data-l]").all()) await layer.check();
	expect((await shows())[0] > plain, "the layers draw nothing");
	for (const mode of ["map", "metatiles", "types", "classify", "3d"]) await page.click(`button[data-mode="${mode}"]`);
	await page.click("text=Models on this map");
	await page.waitForFunction(() => window.viewer && document.querySelector("#location").value === "Oldale Town");
}

const models = onlyMaps ? [] : [visit(), ...Array.from({ length: PAGES }, (_, i) => everyModel(i))];
const drew = (await Promise.all([visitMap(), ...models])).slice(2);
await browser.close();
server.close();
problems.push(...drew.flatMap((r) => r.bad));
if (problems.length) {
	console.error([...new Set(problems)].join("\n"));
	process.exit(1);
}
console.log(onlyMaps ? "viewer: the map page works" : `viewer: ${drew.reduce((n, r) => n + r.drawn, 0)} models drawn, comments and ROM picker work`);
