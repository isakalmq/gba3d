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
            # Only the right hand holds a microphone, a staff or a pole. The other arm swings.
            one = recipe["arms"] in ("microphone", "staff", "carry")
            self.check_arms(data, "R" if one else "LR", clips)
        if recipe.get("stands"):
            self.check_arms(data, "R" if recipe["stands"] == "chin" else "LR", {"Idle"})
        if recipe.get("swims"):
            self.check_waterline(data, body)
        for part in data["meshes"][body["mesh"]]["primitives"]:
            self.assertTrue({"NORMAL", "COLOR_0", "WEIGHTS_0", "JOINTS_0"} <= part["attributes"].keys())

    def check_wrist(self, data):
        """The client puts the wrist on a handlebar: it has to be where the mitten starts."""
        nodes = {n["name"]: n for n in data["nodes"]}
        for side in "LR":
            forearm = nodes["Fist." + side]["translation"]
            self.assertAlmostEqual(forearm[1], 0.23, delta=0.03)

    def check_waterline(self, data, body):
        """The origin is on the water: hardly anything is below it, and the head and arms are above."""
        parts = [data["accessors"][p["attributes"]["POSITION"]] for p in data["meshes"][body["mesh"]]["primitives"]]
        self.assertGreater(min(p["min"][1] for p in parts), -0.1)
        self.assertGreater(max(p["max"][1] for p in parts), 1.5)

    def check_arms(self, data, sides, clips):
        """Folded hands stay folded: one rotation from the first to the last key of each of these clips."""
        names = {bone + side for bone in ("UpperArm.", "LowerArm.") for side in sides}
        bones = {i for i, n in enumerate(data["nodes"]) if n["name"] in names}
        self.assertEqual(len(bones), len(names))
        for clip in (a for a in data["animations"] if a["name"] in clips):
            for channel in clip["channels"]:
                target = channel["target"]
                if target.get("node") in bones and target["path"] == "rotation":
                    keys = data["accessors"][clip["samplers"][channel["sampler"]]["input"]]["count"]
                    self.assertLessEqual(keys, 2, clip["name"])

    def check_appearance(self, data, recipe):
        materials = {m["name"]: m["pbrMetallicRoughness"] for m in data["materials"]}
        required = {"Skin", "Face"}
        if recipe.get("swims"):
            # Only what shows above the water, and foam.
            required.add("Foam")
        else:
            required.update({"Shirt"} if recipe.get("barefoot") else {"Shirt", "Shoes"})
        if recipe.get("goggles"):
            required.update(("Goggles", "Lenses"))
        for extra, name in (("ring", "Ring"), ("wings", "Wings")):
            if recipe.get(extra):
                required.add(name)
        if recipe.get("top", {}).get("apron"):
            required.add("Trim")
        if recipe.get("coat"):
            required.add("Coat")
        if recipe.get("glasses"):
            required.add("Glasses")
        held = {
            "console": ("Console", "Screen"),
            "microphone": ("Mic", "MicHead"),
            "camera": ("Camera", "Lens"),
            "staff": ("Staff", "Stone"),
            "net": ("Net", "Pole"),
            "rod": ("Pole", "Line", "Float"),
        }
        required.update(held.get(recipe.get("holds"), ()))
        # Trim in a colour that another piece already has shares that piece's material.
        for piece, colour, names in (
            ("hat", "band", {"Band"}),
            ("hat", "emblem", {"Emblem", "Band"}),
            ("hat", "front", {"Front", "Band"}),
            ("hat", "horns", {"Horns", "Emblem"}),
            ("top", "mark", {"Mark", "Emblem"}),
            ("top", "cuff_colour", {"Cuffs"}),
            ("jacket", "lapels", {"Lapel"}),
            ("jacket", "bands", {"Armband"}),
            ("jacket", "edge", {"Edge", "Emblem"}),
            ("bottom", "warmers", {"Warmers", "Wristband"}),
            ("top", "necklace", {"Necklace"}),
            ("jacket", "pockets", {"Pocket"}),
            ("top", "panels", {"Panel", "Band"}),
            ("gloves", "colour", {"Glove", "Band", "Zip", "Emblem", "Collar", "Cuffs"}),
            ("bag", "colour", {"Bag", "Belt"}),
            ("bottom", "anklets", {"Anklets", "Hat"}),
            ("bottom", "leggings", {"Leggings", "Accent"}),
            ("top", "stripe", {"Stripe"}),
            ("top", "buttons", {"Buttons", "Trim", "Collar"}),
            ("jacket", "colour", {"Coat"}),
            ("neckwear", "colour", {"Tie", "Accent", "Band", "Collar", "Piping"}),
        ):
            if isinstance(recipe.get(piece), dict) and recipe[piece].get(colour):
                self.assertTrue(names & materials.keys(), f"no material for the {piece}'s {colour}")
        if recipe.get("buckle"):
            self.assertTrue({"Buckle", "Necklace", "Emblem"} & materials.keys())
        self.assertLessEqual(required, materials.keys())
        if (recipe.get("hat") or {}).get("seams"):
            self.assertIn("baseColorTexture", materials["Hat"])
        if (recipe.get("hat") or {}).get("style") == "knit" and recipe["hat"].get("emblem"):
            self.assertIn("baseColorTexture", materials["Band"])
        if recipe.get("bottom", {}).get("print"):
            self.assertIn("baseColorTexture", materials["Pants"])
        # The textured face must receive the same exposure as the skin around it.
        body = next(n for n in data["nodes"] if "mesh" in n)
        light = body["extras"]["game_exposure"] * body["extras"]["skin_light"]
        for got in materials["Face"]["baseColorFactor"][:3]:
            self.assertAlmostEqual(got, light, places=5)
        tex = materials["Face"]["baseColorTexture"]["index"]
        self.assertIn("bufferView", data["images"][data["textures"][tex]["source"]])


if __name__ == "__main__":
    unittest.main()
