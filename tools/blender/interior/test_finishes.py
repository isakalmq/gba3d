"""The shared finishes (finish.py): python3 -m unittest tools.blender.interior.test_finishes"""

import json
import re
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUTDOORS = ROOT / "godot/assets/overworld"
SCRIPTS = ROOT / "tools/blender/overworld"
WIRED = dict(
    re.findall(
        r'\{"(set_\w+)", "res://(assets/[\w/]+\.gdshader)"\}', (ROOT / "client/src/world_lighting.cpp").read_text()
    )
)


def material_names(glb: Path) -> set[str]:
    data = glb.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    return {m["name"] for m in json.loads(data[20 : 20 + size]).get("materials", [])}


class Finishes(unittest.TestCase):
    def test_every_finish_has_its_shader(self):
        # finish.py needs Blender's modules, so its table is read as text
        table = re.search(r"ROUGHNESS = \{(.*?)\}", (Path(__file__).parent / "finish.py").read_text(), re.S)
        finishes = re.findall(r'"(\w+)":', table[1])
        self.assertEqual({f"set_{f}" for f in finishes}, set(WIRED))
        for shader in WIRED.values():
            self.assertTrue((ROOT / "godot" / shader).exists(), shader)

    def test_the_models_use_only_finishes_that_exist(self):
        used = set()
        for glb in OUTDOORS.glob("*.glb"):
            for name in material_names(glb):
                if name.startswith("set_"):
                    used.add(re.sub(r"\.\d{3}$", "", name))
                    self.assertIn(re.sub(r"\.\d{3}$", "", name), WIRED, glb.name)
        self.assertEqual(used, set(WIRED), "a finish no model uses")

    def test_outdoor_glass_is_the_shared_glass(self):
        for script in SCRIPTS.glob("*.py"):
            self.assertNotRegex(script.read_text(), r'material\("\w*glass', f"{script.name}: use kit.glass(colour)")


if __name__ == "__main__":
    unittest.main()
