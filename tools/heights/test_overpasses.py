import unittest

import heights as H
import overpasses as OV
import rom as R

GROUND, WATER, LOGS, FACE_E, FACE_W, ROAD, RAMP, RAIL, SIGN, HOUSE = range(1, 11)
BLOCKED = {FACE_E, FACE_W, RAIL, SIGN}


class Table:
    types = {
        "logs": {"ground": "overpass", "model": {"planks": "bridge"}},
        "road": {"ground": "overpass", "model": {"planks": "bridge"}, "deck_height": 2},
        "rail": {"ground": "overpass", "model": "nothing"},
        "platform": {"ground": "overpass", "deck": True, "deck_height": 2},
    }
    parts = {"T": {LOGS: "logs", ROAD: "road", RAMP: "road", RAIL: "rail", HOUSE: "platform"}}
    pieces = {"T": {RAMP: "ramp"}}
    overrides = []


class Maps:
    class data:
        @staticmethod
        def tileset_name(_addr):
            return "T"

    @staticmethod
    def classify(m, x, y):
        mid = m.metatile(x, y)
        return R.BLOCKED if m.collision(x, y) else R.SURFABLE if mid == WATER else R.WALKABLE


def tile(ch):
    """. land (elevation 4), - path below (3), ~ water (1), = logs of one level (4) and # of
    two (15), [ and ] cliff faces; a raised road: D of one level, R of two, V its ramp and v
    the ramp's foot (0), | its rails, S a sign; H a platform (4) that isn't a kit's."""
    mid, level = {
        ".": (GROUND, 4),
        "-": (GROUND, 3),
        "~": (WATER, 1),
        "=": (LOGS, 4),
        "#": (LOGS, 15),
        "[": (FACE_E, 0),
        "]": (FACE_W, 0),
        "D": (ROAD, 4),
        "R": (ROAD, 15),
        "V": (RAMP, 4),
        "v": (RAMP, 0),
        "|": (RAIL, 0),
        "S": (SIGN, 0),
        "H": (HOUSE, 4),
    }[ch]
    return mid | (1 << 10 if mid in BLOCKED else 0) | level << 12


def static(*rows):
    blocks = [tile(ch) for row in rows for ch in row]
    return R.StaticMap(0, 0, "M", "", 0, 0, len(rows[0]), len(rows), blocks, [b & 3 for b in blocks], 1, 1)


GORGE = static(
    "..[~-].",
    "..=##=.",
    "..=##=.",
    "..[~-].",
)


# a road over a path, two tiles up
ROAD_MAP = static(
    "-|DD|-",
    "--RR--",
    "-|SD|-",
    "-|VV|-",
    "-|vv|-",
    "------",
)


class SignTable(Table):
    overrides = [{"map": "M", "at": [2, 2], "use": "road"}]


class OverpassTest(unittest.TestCase):
    def test_the_ground_beside_a_bridge_carries_on_under_it(self):
        (bridge,) = OV.find(Maps, GORGE, Table)
        self.assertEqual(len(bridge.under), 8)
        self.assertEqual(bridge.under[3, 1], (3, 0))
        self.assertEqual(bridge.under[3, 2], (3, 3))
        opened = OV.laid_open(GORGE, [bridge])
        for y in range(4):
            self.assertEqual(opened.blocks[y * 7 : y * 7 + 7], GORGE.blocks[:7])

    def test_people_step_on_at_the_ends_and_not_from_the_path_below(self):
        (bridge,) = OV.find(Maps, GORGE, Table)
        self.assertEqual(bridge.ends, [(1, 1), (1, 2), (6, 1), (6, 2)])

    def test_a_deck_is_level_with_its_ends(self):
        (bridge,) = OV.find(Maps, GORGE, Table)
        levels = {(1, 1): 4, (1, 2): 4, (6, 1): 4, (6, 2): 6}
        self.assertEqual(bridge.land(lambda x, y: levels[x, y]), 4)

    def test_a_raised_road_comes_down_by_its_ramp(self):
        (road,) = OV.find(Maps, ROAD_MAP, SignTable)
        self.assertEqual(road.ends, [(2, 5), (3, 5)])
        rows = {(x, y): rest for x, y, *rest in road.rows(lambda x, y: 1)}
        self.assertEqual(rows[2, 0], [5, 0, 0])  # two tiles over the land, whose ground is under it
        self.assertEqual(rows[2, 1], [5, 1, 1])
        self.assertEqual(rows[2, 2], [5, 0, 2])  # the sign stands on the road
        # each tile's middle, and the slope down south, half the way each
        self.assertEqual(rows[2, 3], [4, 0, 3, 0, -2])
        self.assertEqual(rows[2, 4], [2, 0, 4, 0, -2])
        self.assertNotIn(1, [x for x, y in road.ends])

    def test_a_platform_people_stand_on_is_part_of_the_deck(self):
        (house,) = OV.find(Maps, static("HHDD", "HVD[", "[v[[", "----"), Table)
        self.assertEqual(house.ends, [(1, 3)])
        rows = {(x, y): rest for x, y, *rest in house.rows(lambda x, y: 0)}
        self.assertEqual(rows[0, 0][0], 4)
        self.assertEqual(rows[1, 1][0], 3)

    def test_a_ramp_that_leads_nowhere_is_an_error(self):
        with self.assertRaises(ValueError):
            OV.find(Maps, static("-DVD-"), Table)

    def test_the_banks_of_a_gorge_stand_level_over_its_water(self):
        # one step down on the west side, two columns of face up to the east bank's own
        # height would be two: only the bridge says that the banks are level
        legend = {".": ("flat", True), "~": ("water", True), "[": ("face_e", False), "T": (None, False)}
        g = H.Grid.from_rows([".[~T.", ".[~T."], legend)
        self.assertEqual(H.solve(g).rows(), ["20000", "20000"])
        g.overpasses = [OV.Overpass({}, [(0, 0), (4, 0)])]
        self.assertEqual(H.solve(g).height(4, 0), 2)

    def test_a_bridge_nobody_can_step_onto_is_an_error(self):
        with self.assertRaises(ValueError):
            OV.find(Maps, static("~~~", "~#~", "~~~"), Table)

    def test_a_map_without_bridges_is_itself(self):
        m = static("...", "...")
        self.assertEqual(OV.find(Maps, m, Table), [])
        self.assertIs(OV.laid_open(m, []), m)


if __name__ == "__main__":
    unittest.main()
