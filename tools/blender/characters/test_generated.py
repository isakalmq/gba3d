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
                self.check_animation(data)
                self.check_appearance(data, recipe)

    def check_animation(self, data):
        # Blender versions differ in how they name imported actions. An empty
        # animation export can still look fine when rendered in the rest pose.
        clips = {a["name"] for a in data["animations"] if a["channels"]}
        self.assertEqual(clips, {"Idle", "Walk", "Run", "Jump", "SitDown"})
        (body,) = (n for n in data["nodes"] if "mesh" in n)
        joints = {data["nodes"][i]["name"] for i in data["skins"][body["skin"]]["joints"]}
        self.assertTrue({"Head", "Hips", "Foot.L", "Foot.R"} <= joints)
        for part in data["meshes"][body["mesh"]]["primitives"]:
            self.assertTrue({"NORMAL", "COLOR_0", "WEIGHTS_0", "JOINTS_0"} <= part["attributes"].keys())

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
        self.assertTrue(required <= materials.keys())
        # The textured face must receive the same exposure as the skin around it.
        body = next(n for n in data["nodes"] if "mesh" in n)
        exposure = body["extras"]["game_exposure"]
        self.assertEqual(materials["Face"]["baseColorFactor"], [exposure] * 3 + [1])
        tex = materials["Face"]["baseColorTexture"]["index"]
        self.assertIn("bufferView", data["images"][data["textures"][tex]["source"]])


if __name__ == "__main__":
    unittest.main()
