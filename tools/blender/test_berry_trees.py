"""Every berry tree the game can grow has a model at every stage, where the client looks for it."""

import json
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "godot" / "assets"


def mesh_nodes(path):
    data = path.read_bytes()
    doc = json.loads(data[20 : 20 + struct.unpack_from("<I", data, 12)[0]])
    return {node["name"] for node in doc["nodes"] if "mesh" in node}


class BerryTrees(unittest.TestCase):
    def test_every_kind_has_every_stage(self):
        plants = json.loads((ROOT / "native/data/bpee.json").read_text())["plants"]
        models = json.loads((ASSETS / "characters/looks_bpee.json").read_text())["plants"]
        self.assertEqual(sorted(models), sorted(plants["stages"]))
        for kind in plants["images"]:
            for stage in plants["stages"]:
                file, mesh = models[stage].replace("{kind}", kind).split("#")
                with self.subTest(kind=kind, stage=stage):
                    self.assertIn(mesh, mesh_nodes(ASSETS / f"{file}.glb"))


if __name__ == "__main__":
    unittest.main()
