// What people say about the models: kept in the browser, and written out for an agent to act on.
// Every preview on the site shares them, since they are about the models and not about a build.

const KEY = "gba3d-model-comments";

export class Comments {
	constructor(storage) {
		this.storage = storage;
		try {
			this.all = JSON.parse(storage.getItem(KEY)) ?? {};
		} catch {
			this.all = {};
		}
	}

	of(id) {
		return this.all[id] ?? [];
	}

	get count() {
		return Object.values(this.all).reduce((n, said) => n + said.length, 0);
	}

	/** `comment`: {text, view, variant, revision}. Throws when the browser won't keep it. */
	add(id, comment) {
		this.keep({ ...this.all, [id]: [...this.of(id), comment] });
	}

	remove(id, index) {
		const { [id]: said, ...others } = this.all;
		const left = said.filter((_, i) => i !== index);
		this.keep(left.length ? { ...others, [id]: left } : others);
	}

	clear() {
		this.keep({});
	}

	keep(all) {
		this.storage.setItem(KEY, JSON.stringify(all));
		this.all = all;
	}
}

/** "23 times on 14 maps". */
export function usage(item) {
	if (item.person?.player) return "The player";
	if (!item.count) return item.group === "other" ? "Not counted" : "Placed by scripts only";
	const times = item.count === 1 ? "once" : `${item.count.toLocaleString("en")} times`;
	return `${times[0].toUpperCase()}${times.slice(1)} on ${item.maps} ${item.maps === 1 ? "map" : "maps"}`;
}

/** The files an item's look comes from, for whoever fixes it. */
export function sources(item) {
	const models = [...new Set(item.variants.map((v) => v.model))];
	const out = models.map((m) => `godot/assets/${m}.glb`);
	if (models.some((m) => m.startsWith("characters/generated/")))
		out.push(`tools/blender/characters/recipes_bpee.json (${models[0].split("/").pop().toUpperCase()})`);
	return out;
}

/** Every comment as Markdown: one section per thing, the most used first. */
export function report(items, comments, maps, revision) {
	const about = items.filter((i) => comments.of(i.id).length).sort((a, b) => b.count - a.count);
	const known = new Set(items.map((i) => i.id));
	const gone = Object.keys(comments.all).filter((id) => !known.has(id));
	const lines = ["# Fixes to gba3d's 3D models", "", `From the model viewer at ${revision}. Each section is one model, with what to fix.`];
	const say = (id) => comments.of(id).forEach((c, i) => {
		const seen = [c.variant, c.view && `seen from ${c.view}`, c.revision !== revision && `written at ${c.revision}`].filter(Boolean).join(", ");
		lines.push(`${i + 1}. ${c.text.trim().replace(/\n/g, "\n   ")}${seen ? ` (${seen})` : ""}`);
	});
	for (const item of about) {
		const [place] = item.places;
		lines.push("", `## ${item.name} (\`${item.id}\`)`, "");
		lines.push(`- Kind: ${item.group}`);
		lines.push(`- Files: ${sources(item).map((s) => `\`${s}\``).join(", ") || "no model yet"}`);
		lines.push(`- In the game: ${usage(item).toLowerCase()}${place ? `, such as ${maps[place[0]][0]} at (${place[1]}, ${place[2]})` : ""}`);
		lines.push("");
		say(item.id);
	}
	for (const id of gone) {
		lines.push("", `## \`${id}\` (no longer in the viewer)`, "");
		say(id);
	}
	return lines.join("\n") + "\n";
}
