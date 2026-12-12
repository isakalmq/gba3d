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
        self.assertEqual(t.style("M", 3, 4, 0x220, "gTileset_A", "MB_WATERFALL"), "fall")   # map tile first
        self.assertEqual(t.style("M", 0, 0, 0x010, "gTileset_A", "MB_WATERFALL"), "ash")    # then map metatile
        self.assertEqual(t.style("N", 0, 0, 0x220, "gTileset_A", "MB_WATERFALL"), "fall")   # then behavior
        self.assertEqual(t.style("N", 0, 0, 0x240, "gTileset_A", ""), "ash")                # then tileset range
        self.assertEqual(t.style("N", 0, 0, 0x241, "gTileset_A", ""), "rock")               # tileset default
        self.assertEqual(t.style("N", 0, 0, 0x241, "gTileset_B", ""), "rock")               # table default

    def test_patterns(self):
        # a block found whole takes the pattern's style; a lone piece of it doesn't
        import rom as R
        t = table({**TABLE, "styles": {**TABLE["styles"], "boulder": {"shape": "creased", "mound": True}},
                   "patterns": [{"tileset": "gTileset_A", "rows": ["010 011", "012 013"], "style": "boulder"}]})
        ids = [0x10, 0x11, 0x10, 0x12, 0x13, 0x00]
        m = R.StaticMap(0, 0, "N", "", 0, 0, 3, 2, ids, [0] * 6, 1, 2)
        at = t.at_patterns(m, lambda mid: "gTileset_A")
        self.assertEqual(sorted(at), [(0, 0), (0, 1), (1, 0), (1, 1)])
        self.assertEqual(t.style("N", 1, 1, 0x13, "gTileset_A", "", at), "boulder")
        self.assertEqual(t.style("N", 2, 0, 0x10, "gTileset_A", "", at), "rock")
        self.assertEqual(t.style("M", 0, 0, 0x10, "gTileset_A", "", at), "ash")   # a map's own metatile still wins

    def test_rejects_unknown(self):
        with self.assertRaises(ValueError):
            table({**TABLE, "behaviors": {"MB_X": "lava"}})
        with self.assertRaises(ValueError):
            table({**TABLE, "styles": {**TABLE["styles"], "rock": {"shape": "pointy"}}})

    def test_shipped_table_loads(self):
        ST.StyleTable()


if __name__ == "__main__":
    unittest.main()


class ObjectTableTests(unittest.TestCase):
    def test_lookup_and_check(self):
        import objects as OB
        t = OB.ObjectTable(_write({"patterns": [{"type": "sign", "primary": "gTileset_A", "rows": ["?010 011"]}],
                                   "tiles": {"gTileset_A": {"0x012": "unknown"}}}))
        self.assertEqual(t.of_metatile("gTileset_A", 0x10), "sign")
        self.assertEqual(t.of_metatile("gTileset_A", 0x12), "unknown")
        self.assertIsNone(t.of_metatile("gTileset_A", 0x13))
        self.assertIsNone(t.of_metatile("gTileset_B", 0x10))
        with self.assertRaises(ValueError):
            OB.ObjectTable(_write({"tiles": {"gTileset_A": {"0x010": "spaceship"}}}))
        with self.assertRaises(ValueError):   # a secondary id with no secondary tileset named
            OB.ObjectTable(_write({"patterns": [{"type": "sign", "primary": "gTileset_A", "rows": ["210"]}]}))

    def test_shipped_table_loads(self):
        import objects as OB
        OB.ObjectTable()


def _write(d):
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(d, f)
    f.close()
    return Path(f.name)
