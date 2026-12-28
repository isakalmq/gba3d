"""What tools/web_project.py accepts as a light copy of a character (no Blender needed)."""

import copy
import unittest

from tools.web_project import CHARACTERS, ROOT, problems, read_glb, triangles


class LightCopies(unittest.TestCase):
    def setUp(self):
        self.full = read_glb(ROOT / "godot" / CHARACTERS / "brendan_normal.glb")[0]
        self.light = copy.deepcopy(self.full)
        for mesh in self.light["meshes"]:
            for primitive in mesh["primitives"]:
                self.light["accessors"][primitive["indices"]]["count"] //= 3

    def test_fewer_triangles_alone_is_fine(self):
        self.assertLess(triangles(self.light), triangles(self.full))
        self.assertEqual(problems(self.full, self.light), [])

    def test_a_copy_must_be_lighter(self):
        self.assertEqual(len(problems(self.full, self.full)), 1)

    def test_nothing_else_may_go_missing(self):
        self.light["materials"].pop()
        self.light["animations"].pop()
        self.assertEqual(problems(self.full, self.light), ["its materials differ", "its animations differ"])


if __name__ == "__main__":
    unittest.main()
