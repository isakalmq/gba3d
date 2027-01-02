// Where the page gets the ROM: from the server on this computer (build.py --serve), from what it kept
// before, or from the game, when that was played in this browser on the same site. Nothing is sent anywhere.

const OWN = "gba3d-model-viewer", STORE = "files", ROM = "rom.gba";
const GAME = "/userfs", GAME_STORE = "FILE_DATA"; // Emscripten's IDBFS, where Godot keeps user://

const answer = (request) => new Promise((done, failed) => {
	request.onsuccess = () => done(request.result);
	request.onerror = () => failed(request.error);
});

async function open(name) {
	const request = indexedDB.open(name, name === OWN ? 1 : undefined);
	if (name === OWN) request.onupgradeneeded = () => request.result.createObjectStore(STORE);
	return answer(request);
}

async function kept() {
	const db = await open(OWN);
	const buffer = await answer(db.transaction(STORE).objectStore(STORE).get(ROM));
	db.close();
	return buffer ? [buffer] : [];
}

async function games() {
	// opening a database that isn't there would make an empty one, which the game couldn't use
	const names = (await indexedDB.databases?.()) ?? [];
	if (!names.some((d) => d.name === GAME)) return [];
	const db = await open(GAME);
	const found = [];
	if (db.objectStoreNames.contains(GAME_STORE)) {
		const files = db.transaction(GAME_STORE).objectStore(GAME_STORE);
		const roms = (await answer(files.getAllKeys())).filter((k) => String(k).endsWith(`/${ROM}`));
		for (const key of roms) {
			const { contents } = (await answer(files.get(key))) ?? {};
			if (contents) found.push(contents.slice().buffer);
		}
	}
	db.close();
	return found;
}

async function served() {
	if (!["localhost", "127.0.0.1"].includes(location.hostname)) return [];
	const got = await fetch("/" + ROM);
	return got.ok ? [await got.arrayBuffer()] : [];
}

/** A ROM that is `right`, or null. */
export async function findRom(right) {
	for (const place of [served, kept, games]) {
		try {
			const buffer = (await place()).find(right);
			if (buffer) return buffer;
		} catch (error) {
			console.warn("looking for the ROM:", error);
		}
	}
	return null;
}

/** Keeps the ROM for the next visit; whether it could. Without storage it is asked for again then. */
export async function keepRom(buffer) {
	try {
		const db = await open(OWN);
		await answer(db.transaction(STORE, "readwrite").objectStore(STORE).put(buffer, ROM));
		db.close();
		return true;
	} catch (error) {
		console.warn("the ROM wasn't kept:", error);
		return false;
	}
}
