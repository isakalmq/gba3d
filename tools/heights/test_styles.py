"""Tests for styles.py and objects.py: their tables' lookups and checks (no decomp needed)."""

import json
import tempfile
import unittest
from pathlib import Path

import styles as ST

TABLE = {
    "default": "rock",
    "styles": {"rock": {"shape": "creased"}, "ash": {"shape": "rounded"}, "fall": {"shape": "smooth"}},
    "behaviors": {"MB_WATERFALL": "fall"},
    "tilesets": {"gTileset_A": {"default": "rock", "0x220-0x22F,0x240": "ash"}},
    "maps": {"M": {"metatiles": {"0x010": "ash"}, "tiles": {"3,4": "fall"}}},
}


def table(d):
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(d, f)
    f.close()
    return ST.StyleTable(Path(f.name))


class StyleTableTests(unittest.TestCase):
    def test_ranges(self):
        self.assertEqual(ST.parse_ranges("0x220-0x22F, 0x240"), [(0x220, 0x22F), (0x240, 0x240)])

    def test_precedence(self):
        t = table(TABLE)
        self.assertEqual(t.style("M", 3, 4, 0x220, "gTileset_A", "MB_WATERFALL"), "fall")  # map tile first
        self.assertEqual(t.style("M", 0, 0, 0x010, "gTileset_A", "MB_WATERFALL"), "ash")  # then map metatile
        self.assertEqual(t.style("N", 0, 0, 0x220, "gTileset_A", "MB_WATERFALL"), "fall")  # then behavior
        self.assertEqual(t.style("N", 0, 0, 0x240, "gTileset_A", ""), "ash")  # then tileset range
        self.assertEqual(t.style("N", 0, 0, 0x241, "gTileset_A", ""), "rock")  # tileset default
        self.assertEqual(t.style("N", 0, 0, 0x241, "gTileset_B", ""), "rock")  # table default

    def test_rejects_unknown(self):
        with self.assertRaises(ValueError):
            table({**TABLE, "behaviors": {"MB_X": "lava"}})
        with self.assertRaises(ValueError):
            table({**TABLE, "styles": {**TABLE["styles"], "rock": {"shape": "pointy"}}})

    def test_shared_palette_pools_cliff_samples_without_changing_shape(self):
        class Graphics:
            def names(self):
                return ["gTileset_A"]

            def is_secondary(self, _):
                return False

            def metatile(self, pri, sec, mid):
                return [(128, 112, 80)] if mid == 0x220 else [(220, 202, 180)]

        styles = {**TABLE["styles"], "ash": {"shape": "rounded", "palette": "rock"}}
        t = table({**TABLE, "styles": styles})
        roles = {"gTileset_A": {"0x220": "face_s", "0x110": "lip_n"}}
        colours = ST.palettes(t, roles, Graphics())
        self.assertEqual(colours["ash"], colours["rock"])
        self.assertEqual(colours["ash"]["face"], "#807050")
        self.assertEqual(colours["rock"]["top"], "#dccab4")
        self.assertEqual(t.params["ash"]["shape"], "rounded")
        with self.assertRaises(ValueError):
            table({**TABLE, "styles": {**styles, "ash": {"shape": "rounded", "palette": "missing"}}})

    def test_shipped_table_loads(self):
        ST.StyleTable()


if __name__ == "__main__":
    unittest.main()


class ObjectTableTests(unittest.TestCase):
    def test_lookup_and_check(self):
        import objects as OB

        t = OB.ObjectTable(
            _write(
                {
                    "patterns": [{"type": "sign", "primary": "gTileset_A", "rows": ["?010 011"]}],
                    "tiles": {"gTileset_A": {"0x012": "unknown"}},
                }
            )
        )
        self.assertEqual(t.of_metatile("gTileset_A", 0x10), "sign")
        self.assertEqual(t.of_metatile("gTileset_A", 0x12), "unknown")
        self.assertIsNone(t.of_metatile("gTileset_A", 0x13))
        self.assertIsNone(t.of_metatile("gTileset_B", 0x10))
        with self.assertRaises(ValueError):
            OB.ObjectTable(_write({"tiles": {"gTileset_A": {"0x010": "spaceship"}}}))
        with self.assertRaises(ValueError):  # a secondary id with no secondary tileset named
            OB.ObjectTable(_write({"patterns": [{"type": "sign", "primary": "gTileset_A", "rows": ["210"]}]}))

    def test_what_lies_under_an_object_leaves_its_metatiles_to_it(self):
        import objects as OB

        raft = {"type": "raft", "primary": "gTileset_A", "rows": ["010"]}
        sign = {"type": "sign", "primary": "gTileset_A", "rows": ["010"]}
        self.assertEqual(OB.ObjectTable(_write({"patterns": [raft, sign]})).of_metatile("gTileset_A", 0x10), "raft")
        t = OB.ObjectTable(_write({"patterns": [{**raft, "part": False}, sign]}))
        self.assertEqual(t.of_metatile("gTileset_A", 0x10), "sign")

    def test_shipped_table_loads(self):
        import objects as OB

        OB.ObjectTable()


def _write(d):
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(d, f)
    f.close()
    return Path(f.name)
