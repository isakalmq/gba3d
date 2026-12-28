"""Check the exported game assets without requiring a running Blender or a ROM.

Run with python3 -m unittest tools.blender.characters.test_generated
"""

import json
from pathlib import Path
import struct
import unittest


HERE = Path(__file__).resolve().parent
MODELS = HERE.parents[2] / "godot/assets/characters/generated"


class CharacterAssets(unittest.TestCase):
    def test_game_exports(self):
        recipes = json.loads((HERE / "recipes_bpee.json").read_text())["characters"]
        for name, recipe in recipes.items():
            with self.subTest(name=name):
                with (MODELS / f"{name.lower()}.glb").open("rb") as f:
                    magic, version, _, size, tag = struct.unpack("<4sIII4s", f.read(20))
                    self.assertEqual((magic, version, tag), (b"glTF", 2, b"JSON"))
                    data = json.loads(f.read(size))
                self.check_animation(data, recipe)
                self.check_appearance(data, recipe)

    def check_animation(self, data, recipe):
        # Blender versions differ in how they name imported actions. An empty
        # animation export can still look fine when rendered in the rest pose.
        clips = {a["name"] for a in data["animations"] if a["channels"]}
        self.assertEqual(clips, {"Idle", "Walk", "Run", "Jump", "SitDown"})
        (body,) = (n for n in data["nodes"] if "mesh" in n)
        joints = {data["nodes"][i]["name"] for i in data["skins"][body["skin"]]["joints"]}
        self.assertTrue({"Head", "Hips", "Foot.L", "Foot.R"} <= joints)
        if recipe.get("rides"):
            self.check_wrist(data)
        if recipe.get("arms"):
            self.check_arms(data)
        for part in data["meshes"][body["mesh"]]["primitives"]:
            self.assertTrue({"NORMAL", "COLOR_0", "WEIGHTS_0", "JOINTS_0"} <= part["attributes"].keys())

    def check_wrist(self, data):
        """The client puts the wrist on a handlebar: it has to be where the mitten starts."""
        nodes = {n["name"]: n for n in data["nodes"]}
        for side in "LR":
            forearm = nodes["Fist." + side]["translation"]
            self.assertAlmostEqual(forearm[1], 0.23, delta=0.03)

    def check_arms(self, data):
        """Folded hands stay folded: one rotation from the first to the last key of every clip."""
        bones = {i for i, n in enumerate(data["nodes"]) if n["name"].startswith(("UpperArm.", "LowerArm."))}
        for clip in data["animations"]:
            for channel in clip["channels"]:
                target = channel["target"]
                if target.get("node") in bones and target["path"] == "rotation":
                    keys = data["accessors"][clip["samplers"][channel["sampler"]]["input"]]["count"]
                    self.assertLessEqual(keys, 2, clip["name"])

    def check_appearance(self, data, recipe):
        materials = {m["name"]: m["pbrMetallicRoughness"] for m in data["materials"]}
        required = {"Skin", "Face", "Shirt", "Shoes"}
        if recipe["top"].get("apron"):
            required.add("Trim")
        if recipe["hair"]["style"] == "bun" and recipe["hair"].get("ties"):
            required.update(("Accent", "Trim"))
        if recipe.get("coat"):
            required.add("Coat")
        if recipe.get("glasses"):
            required.add("Glasses")
        if recipe.get("holds") == "console":
            required.update(("Console", "Screen"))
        # Trim in a colour that another piece already has shares that piece's material.
        for piece, colour, names in (
            ("hat", "band", {"Band"}),
            ("hat", "emblem", {"Emblem"}),
            ("top", "panels", {"Panel"}),
            ("gloves", "colour", {"Glove", "Band", "Zip"}),
            ("bag", "colour", {"Bag"}),
            ("bottom", "leggings", {"Leggings", "Accent"}),
            ("top", "stripe", {"Stripe"}),
            ("top", "buttons", {"Buttons", "Trim", "Collar"}),
            ("jacket", "colour", {"Coat"}),
            ("neckwear", "colour", {"Tie", "Accent", "Band", "Collar"}),
        ):
            if isinstance(recipe.get(piece), dict) and recipe[piece].get(colour):
                self.assertTrue(names & materials.keys(), f"no material for the {piece}'s {colour}")
        self.assertTrue(required <= materials.keys())
        if (recipe.get("hat") or {}).get("seams"):
            self.assertIn("baseColorTexture", materials["Hat"])
        # The textured face must receive the same exposure as the skin around it.
        body = next(n for n in data["nodes"] if "mesh" in n)
        exposure = body["extras"]["game_exposure"]
        self.assertEqual(materials["Face"]["baseColorFactor"], [exposure] * 3 + [1])
        tex = materials["Face"]["baseColorTexture"]["index"]
        self.assertIn("bufferView", data["images"][data["textures"][tex]["source"]])


if __name__ == "__main__":
    unittest.main()
