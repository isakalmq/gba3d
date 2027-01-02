"""Tests for edges.py: the line between two grounds taken from a metatile's pixels (no decomp
needed)."""

import unittest
from types import SimpleNamespace

import edges as ED
import grounds as GR

G, S, RIM = "green", "yellow", "brown"  # pixel colours: the grass, the sand, the sand's rim


def tile(rows):
    """Pixels from 16 rows: g grass, s sand, r rim."""
    assert len(rows) == ED.SIZE and all(len(r) == ED.SIZE for r in rows)
    return [{"g": G, "s": S, "r": RIM}[c] for r in rows for c in r]


def rows(cells):
    s = "".join(c[0] for c in cells)
    return [s[i : i + ED.SIZE] for i in range(0, len(s), ED.SIZE)]


CORNER = ["ggggrrrrrrrrrrrr", "ggrrssssssssssss", "grssssssssssssss"] + ["rsssssssssssssss"] * 13


class OutlineTests(unittest.TestCase):
    def test_the_outer_ground_is_cut_from_the_corner_and_the_rim_stays_inside(self):
        cells = ED.outline(tile(CORNER), ["sand"] * 4, {"grass": {G}})
        self.assertEqual(rows(cells), ["ggggssssssssssss", "ggssssssssssssss", "gsssssssssssssss"] + ["s" * 16] * 13)

    def test_an_unknown_quarter_takes_the_tiles_own_class(self):
        cells = ED.outline(tile(CORNER), [None, "sand", "sand", "sand"], {"grass": {G}})
        self.assertEqual(rows(cells)[1], "gg" + "s" * 14)

    def test_specks_and_gaps_in_a_dotted_rim_are_not_the_outer_ground(self):
        art = ["rgrgrgrgrgrgrgrg"] + ["s" * 16] * 7 + ["ssssggssssssssss"] * 3 + ["s" * 16] * 5
        self.assertIsNone(ED.outline(tile(art), ["sand"] * 4, {"grass": {G}}))

    def test_the_outer_grounds_own_marks_belong_to_it(self):
        # a dash (r) of the grass cut off from the sand, whose own rim stays with it
        art = ["g" * 16, "ggrrrrrrgggggggg", "g" * 16, "r" * 16] + ["s" * 16] * 12
        cells = ED.outline(tile(art), ["sand"] * 4, {"grass": {G}})
        self.assertEqual(rows(cells), ["g" * 16] * 3 + ["s" * 16] * 13)

    def test_the_colour_an_edge_fades_out_in_is_outside_only_along_a_side(self):
        # two fields a thin strip apart: hardly any pixel of it has the grass's own colour
        art = ["rrssssssrrssssss", "grssssssrrssssss"] * 8
        cells = ED.outline(tile(art), ["sand"] * 4, {"grass": {G} | {RIM}})
        self.assertEqual(rows(cells), ["gg" + "s" * 6 + "gg" + "s" * 6] * 16)

    def test_a_strip_along_the_whole_side(self):
        art = ["grssssssssssssss", "ggrsssssssssssss"] * 8
        cells = ED.outline(tile(art), ["sand"] * 4, {"grass": {G}})
        self.assertEqual(rows(cells), ["gsssssssssssssss", "ggssssssssssssss"] * 8)

    def test_quarters_keep_their_own_classes(self):
        cells = ED.outline(tile(CORNER), ["sand", "path", "sand", "path"], {"grass": {G}})
        self.assertEqual(rows(cells)[0], "gggg" + "s" * 4 + "p" * 8)

    def test_nothing_known_has_no_outline(self):
        self.assertIsNone(ED.outline(tile(CORNER), [None] * 4, {"grass": {G}}))

    def test_a_side_of_rim_and_gaps_ends_the_ground(self):
        art = ["rgrgrgrgrgrgrgrg"] + ["s" * 15 + "g"] + ["s" * 16] * 14
        sides = ED.outer_sides(tile(art), ["sand"] * 4, {"sand": {S}}, {"grass": {G}})
        self.assertEqual(sides, [(None, "grass"), (None, "grass"), (None, None), (None, None)])

    def test_the_ground_runs_on_under_a_cliffs_foot(self):
        edge = ["g" * 16, "r" * 16] + ["s" * 16] * 14
        cells = ED.outline(tile(edge), ["sand"] * 4, {"grass": {G}})
        self.assertEqual(rows(ED.run_on(cells, frozenset({0, 1}))), ["s" * 16] * 16)
        # under a corner of the rock only in the half it stands along, so the tile's own corner stays round
        cells = ED.outline(tile(CORNER), ["sand"] * 4, {"grass": {G}})
        self.assertEqual(ED.run_on(cells, frozenset({1})), cells)
        cells = ED.outline(tile(edge), ["sand"] * 4, {"grass": {G}})
        self.assertEqual(rows(ED.run_on(cells, frozenset({1})))[0], "g" * 8 + "s" * 8)

    def test_only_a_narrow_edge_gives_way_to_the_ground_before_a_cliff(self):
        cells = ["grass"] * (6 * ED.SIZE) + ["sand"] * (10 * ED.SIZE)
        self.assertEqual(ED.run_on(cells, frozenset({0, 1})), cells)

    def test_a_path_that_ends_under_a_rocks_corner_keeps_its_round_end(self):
        art = ["g" * 16, "s" * 13 + "ggg"] + ["s" * 14 + "gg"] * 14
        cells = ED.outline(tile(art), ["sand"] * 4, {"grass": {G}})
        self.assertEqual(ED.run_on(cells, frozenset({1})), cells)

    def test_what_stands_beside_the_end_of_a_ground_stands_on_the_next(self):
        ends = [(None, None), ("grass", None)] * 2  # its east side ends in grass
        known = ["sand", "sand", None, None] * 2  # a tile of sand and a sign to its right
        self.assertEqual(GR.beside_edges(known, 2, [ends, None])[:4], ["sand", "sand", "grass", None])
        # not on another level, and not past the sides where the sand goes on
        self.assertEqual(GR.beside_edges(known, 2, [ends, None], [0, 0, 1, 1] * 2), known)
        flipped = [None, None, "sand", "sand"] * 2
        self.assertEqual(GR.beside_edges(flipped, 2, [None, ends]), flipped)


class BehindTests(unittest.TestCase):
    """What a fence or a tree stands on, from its own metatile."""

    LAWN, PATH, FENCE, WALL, ROCK, ODD, TREE, CROWN, LISTED = range(1, 10)

    def outlines(self):
        lawn, path, half = [G] * 256, [S] * 256, ([G] * 8 + [S] * 8) * 16
        bars = ["bar" if i % 2 else None for i in range(256)]
        shown = {  # each metatile's lower layer, and the upper one (None: see-through)
            self.LAWN: (lawn, [None] * 256),
            self.PATH: (path, [None] * 256),
            self.FENCE: (half, bars),
            self.WALL: (half, ["bar"] * 256),
            self.ROCK: (half, bars),
            self.TREE: ((["leaf"] * 12 + [G] * 4) * 8 + ["leaf"] * 128, [None] * 256),
            self.CROWN: ([G] * 2 + ["leaf"] * 252 + [S] * 2, [None] * 256),
            self.LISTED: ([G] * 256, [None] * 256),
            self.ODD: ([RIM] * 256, bars),
        }

        class Graphics:
            def metatile(self, primary, secondary, mid, layers=2):
                lower, upper = shown[mid]
                return [u or c for c, u in zip(lower, upper)] if layers == 2 else lower

        class Maps:
            class data:
                tileset_name = staticmethod(lambda t: t)

            def _attributes(self, tileset):
                return []

        walked = {self.LAWN: "grass", self.PATH: "sand", self.LISTED: "rock"}
        out = ED.Outlines.__new__(ED.Outlines)
        out.maps, out.gfx, out._drawings, out._behind, out._trees = Maps(), Graphics(), {}, {}, {}
        out._colours = {"grass": {G}, "sand": {S}}
        out.table = SimpleNamespace(
            see_through={"fence"},
            grows_on={"tree": ["grass", "sand"]},
            maps={},
            tilesets={"A": {self.LAWN: None, self.PATH: None}},
            of_metatile=lambda ts, mid, name: [walked[mid]] * 4 if mid in walked else None,
        )
        kinds = {self.FENCE: "fence.iron", self.WALL: "fence", self.ODD: "fence", self.ROCK: "rock"}
        kinds |= dict.fromkeys((self.TREE, self.CROWN, self.LISTED), "tree.big")
        out.objects = SimpleNamespace(of_metatile=lambda ts, mid: kinds.get(mid))
        return out

    def test_a_fence_stands_on_the_ground_drawn_between_its_bars(self):
        m = SimpleNamespace(name="TOWN", primary="A", secondary="B")
        out = self.outlines()
        self.assertEqual(out.behind(m, self.FENCE), ["grass", "sand", "grass", "sand"])
        for why, mid in (("hidden", self.WALL), ("no fence", self.ROCK), ("no known ground", self.ODD)):
            with self.subTest(why):
                self.assertEqual(out.behind(m, mid), [None] * 4)

    def test_a_tree_stands_on_the_ground_that_shows_round_it(self):
        m = SimpleNamespace(name="TOWN", primary="A", secondary="B")
        out = self.outlines()
        # lawn beside the crown only, which the quarters the tree fills take too
        self.assertEqual(out.around(m, self.TREE), ["grass"] * 4)
        self.assertEqual(out.around(m, self.CROWN), [None] * 4)  # specks
        self.assertEqual(out.around(m, self.LISTED), ["rock"] * 4)  # the table knows better


if __name__ == "__main__":
    unittest.main()
