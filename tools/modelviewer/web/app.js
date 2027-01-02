// The page: the list of everything with its original beside it, and one thing at a time to turn
// round, compare and comment on.
import { Comments, report, sources, usage } from "./comments.js";
import { Rom } from "./rom.js";
import { findRom, keepRom } from "./rom_store.js";
import { GAME_PITCH, Stage } from "./stage.js";

const $ = (id) => document.getElementById(id);
const GROUPS = { all: "All", people: "People", objects: "Objects", furniture: "Furniture", other: "Other" };
const ANGLES = {
	game: { label: "Game", yaw: 0, pitch: GAME_PITCH, says: "the game's camera" },
	front: { label: "Front", yaw: 0, pitch: 8, says: "the front" },
	left: { label: "Left", yaw: -90, pitch: 8, says: "its right-hand side (west)" },
	back: { label: "Back", yaw: 180, pitch: 8, says: "behind" },
	right: { label: "Right", yaw: 90, pitch: 8, says: "its left-hand side (east)" },
	corner: { label: "Corner", yaw: 40, pitch: 25, says: "the front corner" },
	above: { label: "Above", yaw: 0, pitch: 88, says: "above" },
};
const SIDES = [["south", "Facing us", 0], ["west", "Facing left", 90], ["north", "Facing away", 180], ["east", "Facing right", -90]];
const AROUND = [["Front", 0], ["West side", -90], ["Back", 180], ["East side", 90]];
const MOVES = { Idle: "Stand", Walk: "Walk", Run: "Run" };
const MARGIN = 1; // tiles of the map shown round an object
const sharp = Math.min(2, window.devicePixelRatio || 1);

let site, stage, rom = null;
const comments = new Comments(localStorage);
const state = { group: "all", item: null, variant: null, yaw: 0, pitch: GAME_PITCH, zoom: 1, move: "Idle", model: null, angle: "game" };

function make(tag, props = {}, ...children) {
	const node = Object.assign(document.createElement(tag), props);
	node.append(...children);
	return node;
}

// -- the original --

function toCanvas(picture, canvas = document.createElement("canvas")) {
	canvas.width = picture.width;
	canvas.height = picture.height;
	canvas.getContext("2d").putImageData(new ImageData(picture.data, picture.width, picture.height), 0, 0);
	return canvas;
}

/** An item's original: its sprite, or its tiles on a map with some of what is round them; null without either. */
function original(item, { direction = "south", walking = false, place = placesOf(item)[0] ?? item.places[0], variant = item.variants[0] } = {}) {
	if (!rom) return null;
	if (item.gfx !== undefined) {
		const own = variant?.sprite ?? {};
		return rom.sprite(own.gfx ?? item.gfx, direction, walking, own);
	}
	if (!place) return null;
	const [map, x, y, w, h] = place;
	return [{ picture: rom.map(site.maps[map][1], x - MARGIN, y - MARGIN, w + 2 * MARGIN, h + 2 * MARGIN), frames: 1 }];
}

/** Scales a canvas by a whole number of pixels where it fits into a box (CSS pixels). */
function fit(canvas, width, height, most = 99) {
	const scale = Math.min(width / canvas.width, height / canvas.height, most);
	const even = scale >= 1 ? Math.floor(scale * sharp) / sharp : scale;
	canvas.style.width = `${canvas.width * even}px`;
	canvas.style.height = `${canvas.height * even}px`;
}

// -- where: everywhere, a location (a town with its houses, a route, a cave) or one of its maps --

const somewhere = () => $("location").value;
const where = () => `${$("location").value}/${$("map").value}`;

/** An item's places there, one a map: [map, x, y, w, h, how many on that map]. */
function placesOf(item) {
	if (!somewhere()) return item.places;
	const map = $("map").value;
	return item.places.filter(([at]) => (map ? site.maps[at][0] === map : site.maps[at][2] === somewhere()));
}

const countOf = (item) => placesOf(item).reduce((n, p) => n + p[5], 0);

function timesHere(item) {
	return somewhere() ? usage({ ...item, count: countOf(item), maps: placesOf(item).length }) : usage(item);
}

/** Fills the two pickers. `map` picks one map, by name. */
function locate(place = "", map = "") {
	const inside = site.maps.filter((m) => m[2] === place).map((m) => m[0]);
	$("location").value = place;
	$("map").replaceChildren(make("option", { value: "", textContent: "All its maps" }), ...inside.map((name) => make("option", { value: name, textContent: name.replaceAll("_", " ") })));
	$("map").value = map;
	$("map").hidden = inside.length < 2;
	const address = new URL(location.href);
	if (place) address.searchParams.set("at", map || place);
	else address.searchParams.delete("at");
	history.replaceState(null, "", address);
}

function fillLocations() {
	const places = [...new Set(site.maps.map((m) => m[2]))];
	const kinds = { "Towns and cities": / (Town|City)$/, Routes: /^Route /, "Other places": /./ };
	const options = [make("option", { value: "", textContent: "Everywhere" })];
	for (const [label, kind] of Object.entries(kinds)) {
		const some = places.filter((p) => kind.test(p)).sort((a, b) => a.localeCompare(b, "en", { numeric: true }));
		for (const p of some) places.splice(places.indexOf(p), 1);
		options.push(make("optgroup", { label }, ...some.map((p) => make("option", { value: p, textContent: p }))));
	}
	$("location").replaceChildren(...options);
	// ?at=Route 104 or ?at=OLDALE_TOWN_MART, as the map pages link here
	const at = new URLSearchParams(location.search).get("at");
	const map = site.maps.find((m) => m[0] === at || m[2] === at);
	locate(map?.[2], map?.[0] === at && site.maps.filter((m) => m[2] === map[2]).length > 1 ? at : "");
}

// -- the list --

const watcher = new IntersectionObserver((entries) => {
	for (const entry of entries) {
		entry.target.near = entry.isIntersecting;
		if (entry.isIntersecting) queue(entry.target);
	}
}, { rootMargin: "300px" });
const waiting = [];
let drawing = 0;

/** Draws the cards in view, a few models at a time; one scrolled past before its turn waits for the next time. */
function queue(card) {
	if (!card.drawn && !waiting.includes(card)) waiting.push(card);
	while (drawing < 4 && waiting.length) {
		const next = waiting.shift();
		if (!next.near || next.drawn) continue;
		drawing++;
		drawCard(next).finally(() => {
			drawing--;
			if (waiting.length) queue(waiting[0]);
		});
	}
}

async function drawCard(card) {
	card.drawn = true;
	const { item } = card;
	if (!item.variants.length) return;
	const pane = card.querySelector(".ours");
	try {
		const model = await stage.model(item, item.variants[0]);
		const canvas = make("canvas", { width: pane.clientWidth * sharp, height: pane.clientHeight * sharp });
		canvas.style.width = "100%";
		if (!canvas.width) return void (card.drawn = false); // the list was hidden meanwhile
		stage.draw(model, canvas, { tiles: false });
		pane.replaceChildren(canvas);
	} catch (error) {
		console.error(item.id, error);
		pane.textContent = "Didn't load";
	}
}

function drawOriginal(card) {
	const pane = card.querySelector(".original");
	card.where = where();
	card.querySelector("small").textContent = timesHere(card.item);
	const drawn = original(card.item);
	if (!drawn) return void (pane.textContent = card.item.places.length || card.item.gfx !== undefined ? "Needs the ROM" : "No original");
	const canvas = toCanvas(drawn[0].picture);
	const small = matchMedia("(max-width: 640px)").matches;
	fit(canvas, small ? 76 : 122, small ? 90 : 124, 4);
	pane.replaceChildren(canvas);
}

function cardOf(item) {
	const card = make("button", { className: "card", item });
	card.append(
		make("div", { className: "pair" }, make("div", { className: "original" }), make("div", { className: "ours", textContent: item.variants.length ? "" : "No model yet" })),
		make("div", { className: "about" }, make("strong", { textContent: item.name }), make("small", { textContent: timesHere(item) })),
	);
	card.onclick = () => (location.hash = encodeURIComponent(item.id));
	drawOriginal(card);
	watcher.observe(card);
	return card;
}

const cards = new Map();
let shown = [];

function list() {
	const words = $("search").value.toLowerCase().split(/\s+/).filter(Boolean);
	const keep = (item) => {
		if (somewhere() && !placesOf(item).length) return false;
		if (state.group !== "all" && item.group !== state.group) return false;
		if ($("show").value === "commented" && !comments.of(item.id).length) return false;
		if ($("show").value === "missing" && item.variants.length) return false;
		const text = `${item.name} ${item.id} ${item.places.map((p) => site.maps[p[0]][0]).join(" ")}`.toLowerCase().replaceAll("_", " ");
		return words.every((w) => text.includes(w.replaceAll("_", " ")));
	};
	// the player is always on screen
	const rank = (item, key) => (item.person?.player ? Infinity : key === "count" ? countOf(item) : placesOf(item).length);
	const by = $("sort").value;
	const order = by === "name" ? (a, b) => a.name.localeCompare(b.name) : (a, b) => (rank(b, by) === rank(a, by) ? a.name.localeCompare(b.name) : rank(b, by) - rank(a, by));
	shown = site.items.filter(keep).sort(order);
	$("list").replaceChildren(...shown.map((item) => {
		if (!cards.has(item.id)) cards.set(item.id, cardOf(item));
		const card = cards.get(item.id);
		if (card.where !== where()) drawOriginal(card);
		card.querySelector(".badge")?.remove();
		const said = comments.of(item.id).length;
		if (said) card.querySelector(".about").append(make("span", { className: "badge", textContent: said, title: `${said} comments` }));
		return card;
	}));
	$("none").hidden = shown.length > 0;
	$("comments").textContent = comments.count ? `Comments (${comments.count})` : "Comments";
	for (const button of $("groups").children) button.setAttribute("aria-pressed", button.value === state.group);
}

// -- one thing --

let listScroll = 0;

function route() {
	const item = site.items.find((i) => i.id === decodeURIComponent(location.hash.slice(1)));
	if (item && !state.item) listScroll = scrollY;
	const back = !item && state.item;
	state.item = item ?? null;
	$("detail").hidden = !item;
	$("list").hidden = $("bar").hidden = !!item;
	$("rom").hidden = !!rom;
	document.title = item ? `${item.name} · gba3d models` : "gba3d model viewer";
	if (item) {
		$("none").hidden = true;
		open(item);
	} else {
		list();
		if (back) scrollTo(0, listScroll);
	}
}

function open(item) {
	scrollTo(0, 0);
	$("name").textContent = item.name;
	const places = placesOf(item);
	$("where").textContent = somewhere() ? `${timesHere(item)} (${usage(item).toLowerCase()} in all)` : usage(item);
	$("comment").value = "";
	$("place").replaceChildren(...places.map(([map, x, y], i) => make("option", { value: i, textContent: `${site.maps[map][0].replaceAll("_", " ")} (${x}, ${y})` })));
	$("place").hidden = item.gfx !== undefined || places.length < 1;
	$("variant").replaceChildren(...item.variants.map((v, i) => make("option", { value: i, textContent: v.label })));
	$("variant").hidden = item.variants.length < 2;
	state.move = "Idle";
	$("spin").checked = false;
	facts(item);
	talk();
	look("game");
	choose(0);
}

async function choose(index) {
	const { item } = state;
	const variant = (state.variant = item.variants[index] ?? null);
	state.model = null;
	$("moves").replaceChildren();
	$("sides").replaceChildren();
	$("view").getContext("2d").clearRect(0, 0, $("view").width, $("view").height);
	$("view-says").textContent = variant ? "Loading…" : "No model yet";
	showOriginal();
	if (!variant) return;
	try {
		const model = await stage.model(item, variant);
		if (state.item !== item || state.variant !== variant) return;
		state.model = model;
		$("view-says").textContent = "";
		if (model.moves) $("moves").replaceChildren(...Object.entries(MOVES).map(([clip, label]) => make("button", { value: clip, textContent: label, onclick: () => move(clip) })));
		move("Idle");
		sides();
	} catch (error) {
		console.error(error);
		if (state.variant === variant) $("view-says").textContent = `The model didn't load: ${error.message}`;
	}
}

let film = null; // the original's pictures, with when each is shown

function showOriginal() {
	const { item, move: going, variant } = state;
	film = original(item, { walking: going !== "Idle", place: placesOf(item)[$("place").value || 0], variant });
	$("original").hidden = false;
	const canvas = $("sprite");
	canvas.hidden = !film;
	if (!film) return;
	toCanvas(film[0].picture, canvas);
	const box = canvas.parentElement;
	fit(canvas, box.clientWidth - 16, box.clientHeight - 16, item.gfx !== undefined ? 10 : 5);
}

function move(clip) {
	state.move = clip;
	state.model?.play(clip);
	for (const button of $("moves").children) button.setAttribute("aria-pressed", button.value === clip);
	showOriginal();
}

function look(name) {
	const { yaw, pitch } = ANGLES[name];
	Object.assign(state, { yaw, pitch, zoom: 1, angle: name });
	$("spin").checked = false;
	pressed();
}

function pressed() {
	for (const button of $("angles").children) button.setAttribute("aria-pressed", button.value === state.angle);
	$("seen-from").textContent = state.item?.variants.length ? `Notes that you see it from ${seenFrom()}` : "";
}

function seenFrom() {
	if (state.angle) return ANGLES[state.angle].says;
	const round = ((Math.round(state.yaw) % 360) + 360) % 360;
	return `${round}° round from the front, ${Math.round(state.pitch)}° up`;
}

/** The model from its four sides: people as the game has sprites of them, seen by its camera; things level. */
function sides() {
	const { item, model } = state;
	const person = !!item.person;
	const small = matchMedia("(max-width: 640px)").matches;
	const size = small ? 84 : 200;
	const views = person ? SIDES : AROUND.map(([label, yaw]) => [null, label, yaw]);
	$("sides").replaceChildren(...views.map(([direction, label, yaw]) => {
		const button = make("button", { className: "side", title: "See it from here" });
		const drawn = person && original(item, { direction });
		if (drawn) {
			const sprite = toCanvas(drawn[0].picture);
			sprite.className = "original";
			fit(sprite, size, small ? 64 : 96, small ? 2 : 3);
			button.append(sprite);
		}
		const canvas = make("canvas", { width: size * sharp, height: size * sharp });
		canvas.style.width = `${size}px`;
		const pitch = person ? GAME_PITCH : 20;
		stage.draw(model, canvas, { yaw, pitch, tiles: false });
		button.append(canvas, label);
		button.onclick = () => {
			Object.assign(state, { yaw, pitch, zoom: 1, angle: null });
			pressed();
			$("stage").scrollIntoView({ block: "nearest", behavior: "smooth" });
		};
		return button;
	}));
}

function facts(item) {
	const rows = [["Id", item.id], ["Files", sources(item).join("\n") || "No model yet"]];
	if (item.note) rows.push(["Note", item.note]);
	const maps = item.places.flatMap(([map, , , , , times], i) => {
		const [name, , , group, num] = site.maps[map];
		const text = name.replaceAll("_", " ") + (times > 1 ? ` (${times})` : "");
		return [i ? ", " : "", site.hasMaps ? make("a", { href: `maps/maps/${group}_${num}.html`, textContent: text }) : text];
	});
	if (maps.length) rows.push(["Maps", maps]);
	rows.push(["Build", site.revision]);
	$("facts").replaceChildren(...rows.flatMap(([name, what]) => {
		const value = make("dd");
		value.append(...[what].flat());
		return [make("dt", { textContent: name }), value];
	}));
}

// -- drawing it, as long as it is open --

function resize(canvas) {
	const width = Math.round(canvas.clientWidth * sharp), height = Math.round(canvas.clientHeight * sharp);
	if (canvas.width !== width || canvas.height !== height) Object.assign(canvas, { width, height });
}

let last = 0, drawnFrame = null;

function tick(now) {
	requestAnimationFrame(tick);
	const delta = Math.min(0.1, (now - last) / 1000);
	last = now;
	const { item, model } = state;
	if (!item) return;
	if (film?.length > 1) {
		let at = ((now / 1000) * 60) % film.reduce((n, f) => n + f.frames, 0);
		const frame = film.find((f) => (at -= f.frames) < 0) ?? film[0];
		if (frame !== drawnFrame) $("sprite").getContext("2d").putImageData(new ImageData(frame.picture.data, frame.picture.width, frame.picture.height), 0, 0);
		drawnFrame = frame;
	}
	if (!model) return;
	if ($("spin").checked) state.yaw += delta * 40;
	model.update(delta);
	const canvas = $("view");
	resize(canvas);
	stage.draw(model, canvas, { ...state, seconds: now / 1000, tiles: $("tiles").checked });
}

function dragging() {
	const canvas = $("view");
	const fingers = new Map();
	const apart = () => {
		const [a, b] = [...fingers.values()];
		return Math.hypot(a.x - b.x, a.y - b.y);
	};
	const zoom = (by) => (state.zoom = Math.min(8, Math.max(0.5, state.zoom * by)));
	canvas.onpointerdown = (e) => {
		canvas.setPointerCapture(e.pointerId);
		fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
	};
	canvas.onpointermove = (e) => {
		const from = fingers.get(e.pointerId);
		if (!from) return;
		const before = fingers.size === 2 ? apart() : 0;
		fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
		if (fingers.size === 2) return void zoom(apart() / Math.max(1, before));
		state.yaw -= (e.clientX - from.x) * 0.5;
		state.pitch = Math.min(89, Math.max(-20, state.pitch + (e.clientY - from.y) * 0.4));
		state.angle = null;
		$("spin").checked = false;
		pressed();
	};
	canvas.onpointerup = canvas.onpointercancel = (e) => fingers.delete(e.pointerId);
	canvas.addEventListener("wheel", (e) => {
		e.preventDefault();
		zoom(Math.exp(-e.deltaY * 0.0015));
	}, { passive: false });
}

// -- comments --

function talk() {
	const { item } = state;
	$("said").replaceChildren(...comments.of(item.id).map((c, i) => make("li", { textContent: c.text },
		make("small", {}, make("span", { textContent: [c.variant, c.view && `from ${c.view}`, `at ${c.revision}`].filter(Boolean).join(", ") }),
			make("button", { textContent: "Delete", onclick: () => { comments.remove(item.id, i); talk(); } })))));
}

function say(event) {
	event.preventDefault();
	const text = $("comment").value.trim();
	if (!text) return void $("comment").focus();
	const { item, variant } = state;
	const comment = { text, revision: site.revision };
	if (variant) comment.view = seenFrom() + (state.move === "Idle" ? "" : `, ${MOVES[state.move].toLowerCase()}ing`.replace("runing", "running"));
	if (item.variants.length > 1) comment.variant = variant.label;
	try {
		comments.add(item.id, comment);
		$("comment").value = "";
	} catch (error) {
		alert(`This browser didn't keep the comment: ${error.message}`);
	}
	talk();
}

function exporting() {
	const things = Object.keys(comments.all).length;
	$("export-says").textContent = things ? `${comments.count} on ${things} ${things === 1 ? "model" : "models"}. Paste this into a message to an agent.` : "No comments yet. Open a model to write one.";
	$("export-text").value = things ? report(site.items, comments, site.maps, site.revision) : "";
	for (const id of ["export-text", "copy", "download", "clear"]) $(id).hidden = !things;
	$("copy").textContent = "Copy for an agent";
	$("clear").textContent = "Delete all";
	if (!$("export").open) $("export").showModal();
}

async function copy() {
	try {
		await navigator.clipboard.writeText($("export-text").value);
	} catch {
		$("export-text").select(); // no clipboard outside a secure page
		document.execCommand("copy");
	}
	$("copy").textContent = "Copied";
}

function download() {
	const url = URL.createObjectURL(new Blob([$("export-text").value], { type: "text/markdown" }));
	make("a", { href: url, download: "model-comments.md" }).click();
	setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function clear() {
	if ($("clear").textContent !== "Really delete all?") return void ($("clear").textContent = "Really delete all?");
	comments.clear();
	list();
	exporting();
}

// -- the ROM --

function useRom(buffer) {
	rom = new Rom(buffer, site.rom);
	$("rom").hidden = true;
	for (const card of cards.values()) drawOriginal(card);
	if (state.item) {
		showOriginal();
		if (state.model) sides();
	}
}

async function chooseRom() {
	const [file] = $("rom-file").files;
	if (!file) return;
	const buffer = await file.arrayBuffer();
	const problem = Rom.problem(buffer, site.rom);
	if (problem) return void ($("rom-says").textContent = problem);
	useRom(buffer);
	keepRom(buffer);
}

// -- start --

function step(by) {
	const at = shown.indexOf(state.item) + by;
	if (shown[at]) location.hash = encodeURIComponent(shown[at].id);
}

function keys(e) {
	if (!state.item || e.target.closest("textarea, input, select") || $("export").open) return;
	if (e.key === "ArrowLeft") step(-1);
	else if (e.key === "ArrowRight") step(1);
	else if (e.key === "Escape") location.hash = "";
}

function wire() {
	$("groups").append(...Object.entries(GROUPS).map(([value, textContent]) => make("button", { value, textContent, onclick: () => { state.group = value; list(); } })));
	$("angles").append(...Object.entries(ANGLES).map(([value, { label }]) => make("button", { value, textContent: label, onclick: () => look(value) })));
	$("search").oninput = $("sort").onchange = $("show").onchange = list;
	$("location").onchange = () => (locate($("location").value), list());
	$("map").onchange = () => (locate($("location").value, $("map").value), list());
	$("rom-file").onchange = chooseRom;
	$("back").onclick = () => (location.hash = "");
	$("previous").onclick = () => step(-1);
	$("next").onclick = () => step(1);
	$("place").onchange = showOriginal;
	$("variant").onchange = () => choose($("variant").value);
	$("write").onsubmit = say;
	$("comments").onclick = exporting;
	$("copy").onclick = copy;
	$("download").onclick = download;
	$("clear").onclick = clear;
	$("close").onclick = () => $("export").close();
	dragging();
	addEventListener("keydown", keys);
	addEventListener("hashchange", route);
	addEventListener("resize", () => state.item && showOriginal());
}

async function start() {
	const read = async (name) => {
		const answer = await fetch(name);
		if (!answer.ok) throw new Error(`${name}: ${answer.status}`);
		return answer.json();
	};
	let shaders;
	[site, shaders] = await Promise.all([read("catalogue.json"), read("shaders.json")]);
	const found = await findRom((buffer) => !Rom.problem(buffer, site.rom));
	site.hasMaps = (await fetch("maps/maps.js", { method: "HEAD" }).catch(() => null))?.ok;
	$("to-maps").hidden = !site.hasMaps;
	stage = new Stage(shaders);
	window.viewer = { stage, site, state }; // for tests and the console
	wire();
	fillLocations();
	if (found) rom = new Rom(found, site.rom);
	list();
	route();
	requestAnimationFrame(tick);
}

start().catch((error) => {
	console.error(error);
	$("none").hidden = false;
	$("none").textContent = `The viewer didn't start: ${error.message}`;
});
