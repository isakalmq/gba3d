import assert from "node:assert/strict";
import test from "node:test";
import { Comments, report, sources, usage } from "./web/comments.js";

const storage = () => {
	const kept = {};
	return { getItem: (k) => kept[k] ?? null, setItem: (k, v) => (kept[k] = v) };
};
const NURSE = { id: "NURSE", name: "Nurse", group: "people", count: 18, maps: 18, places: [[0, 7, 2, 1, 1]], variants: [{ model: "characters/generated/nurse" }] };
const LAMP = { id: "lamppost", name: "Lamp post", group: "objects", count: 1, maps: 1, places: [], variants: [{ model: "overworld/lamppost" }] };
const MAPS = [["OLDALE_TOWN_POKEMON_CENTER_1F", 0]];

test("comments outlive the page and can be taken back", () => {
	const browser = storage();
	const comments = new Comments(browser);
	comments.add("NURSE", { text: "one" });
	comments.add("NURSE", { text: "two" });
	comments.remove("NURSE", 0);
	assert.deepEqual(new Comments(browser).all, { NURSE: [{ text: "two" }] });
	comments.remove("NURSE", 0);
	assert.equal(new Comments(browser).count, 0);
});

test("the export has every commented model with its files, the most used first", () => {
	const comments = new Comments(storage());
	comments.add("lamppost", { text: "Too thin", view: "the front", revision: "new" });
	comments.add("NURSE", { text: "Cap is\ntoo small", view: "behind", revision: "old" });
	comments.add("gone", { text: "Still here", revision: "old" });
	const text = report([LAMP, NURSE], comments, MAPS, "new");
	assert.ok(text.indexOf("## Nurse (`NURSE`)") < text.indexOf("## Lamp post (`lamppost`)"));
	assert.match(text, /1\. Cap is\n {3}too small \(seen from behind, written at old\)/);
	assert.match(text, /1\. Too thin \(seen from the front\)/);
	assert.match(text, /`godot\/assets\/overworld\/lamppost\.glb`/);
	assert.match(text, /18 times on 18 maps, such as OLDALE_TOWN_POKEMON_CENTER_1F at \(7, 2\)/);
	assert.match(text, /## `gone` \(no longer in the viewer\)\n\n1\. Still here/);
});

test("how often, and from which files", () => {
	assert.equal(usage(LAMP), "Once on 1 map");
	assert.deepEqual(sources(NURSE), ["godot/assets/characters/generated/nurse.glb", "tools/blender/characters/recipes_bpee.json (NURSE)"]);
});
