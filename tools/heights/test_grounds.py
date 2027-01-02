"""Tests for grounds.py: the table's checks and the filling in of unknown ground (no decomp
needed)."""

import json
import tempfile
import unittest
from pathlib import Path

import grounds as GR

CLASSES = {"grass": "#00ff00", "path": "#ffffff", "water": "#0000ff", "covered": "#ff00ff", "none": "#000000"}


def table(d):
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(d, f)
    f.close()
    return GR.GroundTable(Path(f.name))


def grid(rows):
    """Cells from rows: g grass, p path, w water, ? unknown."""
    names = {"g": "grass", "p": "path", "w": "water", "?": None}
    return [names[c] for r in rows for c in r], len(rows[0]), len(rows)


def letters(cells, w):
    short = {"grass": "g", "path": "p", "water": "w", "none": "#"}
    s = "".join(short[c] for c in cells)
    return [s[i : i + w] for i in range(0, len(s), w)]


class GroundTableTests(unittest.TestCase):
    def test_petalburg_doorstep(self):
        table = GR.GroundTable()
        self.assertEqual(table.of_metatile("gTileset_Petalburg", 0x201), ["sand"] * 4)
        self.assertEqual(table.of_metatile("gTileset_General", 0x001), ["grass"] * 4)

    def test_a_class_or_one_per_quarter(self):
        t = table(
            {
                "classes": CLASSES,
                "tilesets": {"gTileset_A": {"0x001": "grass", "0x002": ["grass", None, "path", "path"]}},
            }
        )
        self.assertEqual(t.of_metatile("gTileset_A", 1), ["grass"] * 4)
        self.assertEqual(t.of_metatile("gTileset_A", 2), ["grass", None, "path", "path"])
        self.assertIsNone(t.of_metatile("gTileset_A", 3))

    def test_an_example_is_a_metatile_or_one_quarter_of_it(self):
        self.assertEqual(GR.parse_example("gTileset_General 0x05e"), ("gTileset_General", 0x05E, [0, 1, 2, 3]))
        self.assertEqual(GR.parse_example("gTileset_General 0x05e sw"), ("gTileset_General", 0x05E, [2]))

    def test_unknown_classes_are_refused(self):
        with self.assertRaises(ValueError):
            table({"classes": CLASSES, "tilesets": {"gTileset_A": {"0x001": "lava"}}})
        with self.assertRaises(ValueError):
            table({"classes": CLASSES, "behaviors": {"MB_SAND": "sand"}})
        with self.assertRaises(ValueError):
            table({"classes": {"grass": "#00ff00"}})  # no covered, no none

    def test_map_ground_overrides_take_precedence_on_that_map(self):
        t = table(
            {
                "classes": CLASSES,
                "tilesets": {"gTileset_A": {"0x001": "grass", "0x002": "water"}},
                "maps": {"ROUTE115": {"0x001,0x003-0x005": "path"}},
            }
        )
        for mid in (1, 3, 4, 5):
            self.assertEqual(t.of_metatile("gTileset_A", mid, "ROUTE115"), ["path"] * 4)
        self.assertIsNone(t.of_metatile("gTileset_A", 6, "ROUTE115"))
        self.assertEqual(t.of_metatile("gTileset_A", 1, "ROUTE114"), ["grass"] * 4)
        self.assertEqual(t.of_metatile("gTileset_A", 2, "ROUTE115"), ["water"] * 4)

    def test_blocked_ground_is_kept_apart_from_what_people_walk_on(self):
        t = table(
            {
                "classes": CLASSES,
                "tilesets": {"gTileset_A": {"0x001": "path"}},
                "blocked": {"LAVARIDGE_TOWN": {"0x001-0x002": "grass"}},
            }
        )
        self.assertEqual(t.blocked["LAVARIDGE_TOWN"], {1: ["grass"] * 4, 2: ["grass"] * 4})
        self.assertEqual(t.of_metatile("gTileset_A", 1, "LAVARIDGE_TOWN"), ["path"] * 4)
        with self.assertRaises(ValueError):
            table({"classes": CLASSES, "blocked": {"LAVARIDGE_TOWN": {"0x001": "lava"}}})

    def test_save_writes_a_single_class_once(self):
        t = table(
            {
                "classes": CLASSES,
                "tilesets": {"gTileset_A": {"0x001": ["grass"] * 4, "0x002": ["grass", None, "path", "path"]}},
            }
        )
        t.save()
        saved = json.loads(t.path.read_text())["tilesets"]["gTileset_A"]
        self.assertEqual(saved, {"0x001": "grass", "0x002": ["grass", None, "path", "path"]})

    def test_families(self):
        self.assertEqual(GR.family("paving.brick"), "paving")
        self.assertEqual(GR.family("grass"), "grass")


class TileQuartersTests(unittest.TestCase):
    def test_a_lip_keeps_its_ground_and_a_face_has_none(self):
        import fake_rom
        import rom as R

        maps = R.RomMaps(fake_rom.build())
        m = maps.read(0, 0)
        i = next(
            y * m.width + x
            for y in range(m.height)
            for x in range(m.width)
            if maps.classify(m, x, y) == R.BLOCKED and m.metatile(x, y) < R.METATILES_IN_PRIMARY
        )
        x, y = i % m.width, i // m.width
        t = table(
            {
                "classes": CLASSES,
                "tilesets": {maps.data.tileset_name(m.primary): {f"{m.metatile(x, y):#05x}": "grass"}},
            }
        )
        for role, ground in ((None, None), ("face_s", None), ("corner_out_se", None), ("lip_n", "grass")):
            roles = [None] * (m.width * m.height)
            roles[i] = role
            with self.subTest(role=role):
                self.assertEqual(GR.tile_quarters(t, maps, m, roles)[2 * y * 2 * m.width + 2 * x], ground)


class UnderTreesTests(unittest.TestCase):
    def test_a_tree_keeps_the_kind_of_grass_around_it_but_not_the_street(self):
        names = ("grass", "grass.long", "grass.pale", "path", "covered", "none")
        t = table({"classes": dict.fromkeys(names, "#000000"), "grows_on": {"tree": ["grass", "grass.pale"]}})
        around = ["path", "none", "grass.long", "grass.pale", "path"]
        shown = ["grass", "grass", "grass", "grass", None]
        self.assertEqual(GR.under_trees(t, around, shown), ["grass", "grass", "grass.long", "grass", None])


class ResolveTests(unittest.TestCase):
    def test_only_connected_ground_at_the_same_level_can_fill(self):
        cells, w, h = grid(["w???g"])
        filled = GR.resolve(cells, w, h, {"water"}, [0, 0, 1, 2, 2])
        self.assertEqual(letters(filled, w), ["ww#gg"])

    def test_unknown_ground_takes_the_ground_around_it(self):
        cells, w, h = grid(["gg??pp", "gg??pp"])
        self.assertEqual(letters(GR.resolve(cells, w, h), w), ["gggppp", "gggppp"])

    def test_the_commonest_neighbour_wins(self):
        cells, w, h = grid(["ggg", "g?p", "ggg"])
        self.assertEqual(letters(GR.resolve(cells, w, h), w)[1], "ggp")

    def test_water_only_fills_what_land_cannot_reach(self):
        # a forest by a pond: its trees stand on the grass behind them, however far
        cells, w, h = grid(["g????ww", "g????ww"])
        self.assertEqual(letters(GR.resolve(cells, w, h, {"water"}), w), ["gggggww", "gggggww"])
        # a rock out at sea has only water around it
        cells, w, h = grid(["www", "w?w", "www"])
        self.assertEqual(letters(GR.resolve(cells, w, h, {"water"}), w)[1], "www")

    def test_no_ground_at_all_is_none(self):
        cells, w, h = grid(["??"])
        self.assertEqual(GR.resolve(cells, w, h), ["none", "none"])


if __name__ == "__main__":
    unittest.main()
