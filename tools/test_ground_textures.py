"""Check the packed terrain atlas in a temporary directory, without modifying game assets."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

with patch.object(sys, "path", [str(Path(__file__).parent), *sys.path]):
    import ground_textures as ground


class GroundTextureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "tile.png"
        self.atlas = Path(tmp.name) / "atlas.png"

    def test_invalid_source(self):
        for size in [(32, 16), (32, 32)]:
            with self.subTest(size=size):
                Image.new("RGB", size).save(self.source)
                with self.assertRaises(ValueError):
                    ground.detail(self.source, *ground.CELLS["ash"])

    def test_cells_match_shader_order_and_leave_other_pixels_alone(self):
        self.assertEqual(
            list(ground.CELLS),
            ["ash", "loose_cobbles", "trodden_grass", "ripples", "dug_soil", "dirt_path", "bed_soil"],
        )
        self.assertLessEqual(len(ground.CELLS), ground.COBBLE_CELL)
        self.assertEqual(ground.COBBLE_CELL, 7)
        source = np.arange(32 * 32, dtype=np.uint8).reshape((32, 32))
        Image.fromarray(source).save(self.source)
        for index, name in enumerate(ground.CELLS):
            with (
                self.subTest(name=name),
                patch.object(ground, "ATLAS", self.atlas),
                patch.object(sys, "argv", ["test", name, str(self.source)]),
            ):
                Image.new("RGBA", (128, 128), (1, 2, 3, 4)).save(self.atlas)
                ground.main()
                result = np.array(Image.open(self.atlas))
                self.assertTrue(np.all(result[:, :, 3] == 4))
                changed = np.any(result[:, :, :3] != [1, 2, 3], axis=2)
                expected = np.zeros_like(changed)
                x, y = 32 * (index % 4), 64 + 32 * (index // 4)
                expected[y : y + 32, x : x + 32] = True
                np.testing.assert_array_equal(changed, expected)
