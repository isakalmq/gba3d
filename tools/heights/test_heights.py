"""Run: python3 -m unittest discover -s tools/heights   (needs scipy)"""

import json
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "mapviewer"))
import heights as H  # noqa: E402

# character -> (role, walkable)
LEGEND = {
    ".": ("flat", True),
    "~": ("water", True),
    "T": (None, False),
    "^": ("face_s", False),
    "]": ("face_w", False),
    "[": ("face_e", False),
    "n": ("lip_n", False),
    "v": ("ledge_s", True),
    "c": ("corner_out_nw", False),
    "C": ("corner_in_ne", False),
}


def solve(*rows):
    return H.solve(H.Grid.from_rows(list(rows), LEGEND))


def kinds(res):
    return sorted({b.kind for b in res.bends})


class SolverTests(unittest.TestCase):
    def test_flat(self):
        r = solve("...", "~~~", "...")
        self.assertEqual(set(r.heights), {0})
        self.assertEqual(r.bends, [])

    def test_south_face_rows_each_rise_one_step(self):
        r = solve(".....", ".....", "^^^^^", "^^^^^", ".....")
        self.assertEqual(r.rows(), ["44444", "44444", "22222", "00000", "00000"])
        self.assertEqual(r.bends, [])

    def test_ledge_drops_half_a_step_when_nothing_stops_it(self):
        r = solve(".....", "vvvvv", ".....")
        self.assertEqual(r.rows(), ["11111", "11111", "00000"])
        self.assertEqual(r.bends, [])

    def test_ledge_you_can_walk_around_becomes_a_mound(self):
        r = solve(".......", ".vvvvv.", ".......")
        self.assertEqual(set(r.heights), {0})
        self.assertEqual(kinds(r), ["ledge.prefer"])

    def test_trees_take_the_step_beside_a_ledge(self):
        # the only way around the ledge is through trees: they slope, the ledge keeps its drop
        r = solve(".....T", "vvvvvT", ".....T")
        self.assertEqual(r.rows()[0][:5], "11111")
        self.assertEqual(r.rows()[2][:5], "00000")
        self.assertEqual(r.bends, [])

    def test_tree_in_a_ledge_line_is_inferred(self):
        r = solve("..T..", "vvTvv", ".....")
        self.assertEqual(r.rows()[0], "11111")
        self.assertEqual(r.height(2, 1), 1)
        self.assertEqual(r.bends, [])

    def test_lip_drop_is_at_least_a_step(self):
        r = solve("......", ".TnnT.", ".]..[.", ".T^^T.", "......")
        self.assertEqual(r.height(2, 2), 2)
        self.assertEqual(r.height(2, 1), 2)
        self.assertEqual(r.height(0, 0), 0)
        self.assertEqual(r.bends, [])

    def test_side_face_gets_steeper_when_it_must(self):
        r = solve(".]...", ".]...", ".T^^^", ".T^^^", ".....")
        self.assertEqual(r.height(3, 0), 4)
        self.assertEqual(kinds(r), ["side.prefer"])

    def test_two_columns_of_side_face_are_two_steps(self):
        r = solve("...[[.", "...[[.", "...[[.")
        self.assertEqual(r.rows(), ["444200"] * 3)
        self.assertEqual(r.bends, [])

    def test_outer_corner(self):
        # a plateau one step high: its south-east corner
        r = solve("...[.", "...[.", "^^^c.", ".....")
        self.assertEqual(r.rows(), ["22200", "22200", "00000", "00000"])
        self.assertEqual(r.cost, 0)  # nothing bent, not even a preference

    def test_corner_joins_a_south_face_and_a_side_face(self):
        # a plateau two steps high: two rows of south face, two columns of side face, and
        # a 2x2 corner (high ground to its north-west) where they meet
        r = solve("....[[.", "....[[.", "....[[.", "....[[.", "^^^^cc.", "^^^^cc.", ".......")
        self.assertEqual(r.bends, [])
        self.assertEqual(r.height(0, 0), 4)
        self.assertEqual(r.rows()[0], "4444200")
        self.assertEqual(r.height(5, 5), 0)
        self.assertEqual(r.height(5, 4), 0)

    def test_plateau_edge_drops_past_a_corner(self):
        # Route 113 (84-91, 0-7): a plateau three steps high whose diagonal edge is a
        # staircase of outer corners; the ground beside the corners is the low ground
        g = H.Grid.from_rows(
            ["....cnnn", "...cn...", "..c]....", "Tc]k^^^^", ".]k^^^^^", ".k^^^^C.", "......k^", "........"],
            {
                ".": ("flat", True),
                "T": (None, True),
                "n": ("lip_n", False),
                "c": ("corner_out_se", False),
                "k": ("corner_out_ne", False),
                "C": ("corner_in_ne", False),
                "]": ("face_w", False),
                "^": ("face_s", False),
            },
        )
        r = H.solve(g)
        self.assertEqual(r.height(3, 0), 0)  # (87, 0)
        self.assertEqual(r.height(5, 1), 6)  # the plateau
        self.assertEqual([b for b in r.bends if b.cost >= H.COST["hard"]], [])

    def test_inner_corner(self):
        # high ground to the north and east wraps around low ground to the south-west: a
        # south face runs east into the corner, a side face looking west runs south from it
        r = solve("........", "^^^^^C..", ".....]..", ".....]..")
        self.assertEqual(r.rows(), ["22222222", "00000022", "00000022", "00000022"])
        self.assertEqual(r.cost, 0)

    def test_contradiction_breaks_off_the_path(self):
        # a face whose top is the same walkable ring as its foot: the face gives way, not the ring
        r = solve("...", ".^.", "...")
        self.assertEqual(set(r.heights), {0})
        self.assertEqual(kinds(r), ["face"])

    def test_side_faces_back_to_back_are_a_ridge(self):
        r = solve(".....", ".][..", ".....")
        self.assertEqual(set(r.heights), {0})
        self.assertEqual(r.bends, [])

    def test_lips_dropping_toward_each_other_are_level(self):
        g = H.Grid.from_rows(
            ["TTTT", "TabT", "TTTT"], {"T": (None, False), "a": ("lip_e", False), "b": ("lip_w", False)}
        )
        r = H.solve(g)
        self.assertEqual(r.height(1, 1), r.height(2, 1))
        self.assertEqual(kinds(r), [])
        g = H.Grid.from_rows(["T", "a", "b", "T"], {"T": (None, False), "a": ("lip_s", False), "b": ("lip_n", False)})
        self.assertEqual(kinds(H.solve(g)), [])

    def test_lip_beside_a_corners_low_side(self):
        # lower ground (the corner's foot) north of a cliff top: the lip says how it drops
        for corner in ("corner_out_ne", "corner_in_ne", "corner_out_nw", "corner_in_nw"):
            g = H.Grid.from_rows(["c", "n"], {"c": (corner, False), "n": ("lip_n", False)})
            r = H.solve(g)
            self.assertEqual(r.height(0, 0), r.height(0, 1) - 2, corner)
            self.assertEqual(kinds(r), [], corner)
        g = H.Grid.from_rows(["nc"], {"c": ("corner_out_se", False), "n": ("lip_e", False)})
        self.assertEqual(kinds(H.solve(g)), [])

    def test_east_face_starting_beside_a_west_face(self):
        # Route 105 (29-31, 14-19): a rock one tile wide, its top ending in a corner where
        # an east face starts beside the west face; below, the two faces back to back
        g = H.Grid.from_rows(
            ["~>n.[~", "~].CO~", "~].[~>", "~].[>n", "~]CO].", "~][~<^"],
            {
                "~": ("water", True),
                ".": ("flat", False),
                "]": ("face_w", False),
                "[": ("face_e", False),
                "C": ("corner_in_nw", False),
                "O": ("corner_out_nw", False),
                ">": ("corner_out_se", False),
                "<": ("corner_out_ne", False),
                "n": ("lip_n", False),
                "^": ("face_s", False),
            },
        )
        r = H.solve(g)
        self.assertEqual(r.height(2, 4), 0)  # (30,17) on Route 105
        self.assertEqual(r.height(2, 3), 2)
        self.assertEqual([b for b in r.bends if b.kind != "ridge"], [])

    def test_door_rises_like_the_face_around_it(self):
        # a house front: the door is walkable, and climbs a step like the wall beside it
        g = H.Grid.from_rows(
            ["TTTTT", "^^D^^", "....."],
            {"T": (None, False), "^": ("face_s", False), "D": ("door_s", True), ".": ("flat", True)},
        )
        r = H.solve(g)
        self.assertEqual(r.rows(), ["22222", "00000", "00000"])
        self.assertEqual(r.bends, [])

    def test_ledge_continuing_a_cliff_drops_a_full_step(self):
        # Route 115 (21-22, 58-69): a side face runs south into a ledge along the same
        # edge of one plateau; the ledge drops the face's full step there
        g = H.Grid.from_rows(
            ["..]....", "..]....", "...T...", "...<...", "...<...", "...+vvv", "......."],
            {
                ".": ("flat", True),
                "]": ("face_w", False),
                "<": ("ledge_w", True),
                "v": ("ledge_s", True),
                "+": ("ledge_s+ledge_w", True),
                "T": (None, False),
            },
        )
        r = H.solve(g)
        self.assertEqual(r.height(4, 1), r.height(0, 1) + 2)
        self.assertEqual([b for b in r.bends if b.cost >= H.COST["hard"]], [])

    def test_two_ledges_share_the_step_of_the_cliff_beside_them(self):
        # Lilycove (46-55, 8-12) and the Safari Zone: a terrace between two ledges, in a cliff one
        # step tall. Each ledge drops half a step, though the lower one stands in line with the face.
        g = H.Grid.from_rows(
            ["........", ".Tvvvv..", ".>....<.", "^^vvvv^^", "........"],
            {
                ".": ("flat", True),
                "^": ("face_s", False),
                "v": ("ledge_s", True),
                ">": ("ledge_e", True),
                "<": ("ledge_w", True),
                "T": (None, False),
            },
        )
        r = H.solve(g)
        self.assertEqual(r.rows(), ["22222222", "22222222", "22111122", "00111100", "00000000"])
        self.assertEqual(r.bends, [])

    def test_ledge_beside_a_side_face_shares_its_step(self):
        # the same turned a quarter: a terrace between two ledges in a cliff that looks west
        g = H.Grid.from_rows(
            ["..]..", "..]v.", "..<.<", "..<.<", "..]^.", "..].."],
            {
                ".": ("flat", True),
                "]": ("face_w", False),
                "^": ("ledge_n", True),
                "v": ("ledge_s", True),
                "<": ("ledge_w", True),
            },
        )
        r = H.solve(g)
        self.assertEqual(r.rows(), ["00022", "00022", "00112", "00112", "00022", "00022"])
        self.assertEqual(r.bends, [])

    def test_ground_below_a_ledge_is_level(self):
        # Route 113 (59-60, 10-14): a ledge you can walk around (a mound), with a tree
        # at one of its feet; the tree stands level with the other feet
        g = H.Grid.from_rows(
            ["......", ".vvv..", ".>....", ".>....", ".>T...", "......"],
            {".": ("flat", True), "v": ("ledge_s", True), ">": ("ledge_e", True), "T": (None, False)},
        )
        r = H.solve(g)
        self.assertEqual(r.height(2, 4), r.height(2, 3))
        self.assertNotIn("ledge.level", kinds(r))

    def test_ground_below_a_ledge_turning_a_corner_is_level(self):
        # Route 113 (59, 15): a ledge column turns west along a row at a corner piece;
        # the row's only foot, and the unknown ground beside it, stay level with the
        # column's feet
        g = H.Grid.from_rows(
            ["......", "..>...", "..>...", ".v+...", ".T.T..", "..T...", "......"],
            {
                ".": ("flat", True),
                "v": ("ledge_s", True),
                ">": ("ledge_e", True),
                "+": ("ledge_s+ledge_e", True),
                "T": (None, True),
            },
        )
        r = H.solve(g)
        self.assertEqual({r.height(2, 4), r.height(3, 4), r.height(2, 5)}, {r.height(3, 3)})

    def test_ledges_turning_a_corner_onto_another_terrace(self):
        # Route 112: a staircase; a ledge_s run and a ledge_e column meet at a corner
        # piece but drop onto different terraces, so their feet aren't tied
        g = H.Grid.from_rows(
            ["TTTT>>..", "TTvv+>..", "TT...>..", "TT...>..", "TTTTTTTT"],
            {
                ".": ("flat", True),
                "v": ("ledge_s", True),
                ">": ("ledge_e", True),
                "+": ("ledge_s+ledge_e", True),
                "T": (None, False),
            },
        )
        r = H.solve(g)
        self.assertNotIn("ledge.level", kinds(r))

    def test_pairs_that_still_clash(self):
        # every two roles side by side solve without breaking a hard rule, except these
        expect = set()
        base = [r for r in H.ROLES if r not in ("flat", "water")]
        found = set()
        for a in base:
            for b in base:
                for d, rows in (("E", [a and "ab"]), ("S", ["a", "b"])):
                    g = H.Grid.from_rows(rows, {"a": (a, False), "b": (b, False)})
                    if any(not k.endswith(".prefer") and k != "ridge" for k in kinds(H.solve(g))):
                        found.add((a, d, b))
        self.assertEqual(found, expect)


class RoleTableTests(unittest.TestCase):
    def test_fake_rom_ledge_is_a_mound(self):
        import fake_rom
        import rom as R

        maps = R.RomMaps(fake_rom.build())
        m = maps.read(0, 0)
        g = H.RoleTable().grid(maps, m)
        self.assertEqual(g.roles[g.at(11, 9)], "ledge_s")
        self.assertIsNone(g.roles[g.at(0, 0)])  # blocked wall: unknown
        self.assertEqual(g.roles[g.at(16, 5)], "water")
        r = H.solve(g)
        self.assertEqual(kinds(r), ["ledge.prefer"])

    def test_overrides_win(self):
        import fake_rom
        import rom as R

        maps = R.RomMaps(fake_rom.build())
        m = maps.read(0, 0)
        # the fake ROM's tileset has no symbol, so it's keyed by address
        table = {
            "behaviors": {},
            "tilesets": {f"0x{m.primary:08X}": {"0x002": "lip_n", "0x000": ""}},
            "maps": {m.name: {"metatiles": {"0x005": "flat"}, "tiles": {"0,0": ""}}},
        }
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "roles.json"
            p.write_text(json.dumps(table))
            g = H.RoleTable(p).grid(maps, m)
        self.assertEqual(g.roles[g.at(11, 9)], "flat")  # map metatile override
        self.assertEqual(g.roles[g.at(1, 0)], "lip_n")  # tileset entry
        self.assertIsNone(g.roles[g.at(0, 0)])  # tile override to unknown
        self.assertIsNone(g.roles[g.at(1, 1)])  # grass: "" in the tileset table is unknown
        self.assertEqual(g.sources[g.at(1, 1)], "tileset")

    def test_a_rock_of_four_pieces_is_raised_as_one(self):
        # a sea with a 2x2 rock (ids 0x10-0x13, blocked) and no land; the solver
        # raises the whole rock a step and holds the water around it level
        import rom as R

        rows = ["~~~~~~", "~ab~~~", "~cd~~~", "~~~~~~"]
        ids = {"~": 0x01, "a": 0x10, "b": 0x11, "c": 0x12, "d": 0x13}
        blocks = [ids[ch] | ((0 if ch == "~" else 1) << 10) for row in rows for ch in row]

        class Maps:
            class data:
                behavior_names, tile_classes, surfable = {}, {}, set()

                @staticmethod
                def tileset_name(addr):
                    return "gTileset_T"

            @staticmethod
            def classify(m, x, y):
                return R.BLOCKED if m.collision(x, y) else R.SURFABLE

        m = R.StaticMap(0, 0, "SEA", "", 0, 0, 6, 4, blocks, [0] * 24, 1, 2)
        table = {
            "behaviors": {},
            "tilesets": {"gTileset_T": {"0x010": "corner_out_se"}},
            "rocks": [{"pieces": {"gTileset_T": "10-13"}}],
        }
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "roles.json"
            p.write_text(json.dumps(table))
            g = H.RoleTable(p).grid(Maps, m)
        self.assertEqual(g.roles[g.at(1, 1)], "lip_n+lip_w")
        self.assertEqual(g.sources[g.at(2, 2)], "rock")
        shores = [t for t in H.build_terms(g) if t.kind == "rock.shore"]
        self.assertEqual(len(shores), 8)
        self.assertTrue(all(t.lo == t.hi and abs(t.lo) == 2 for t in shores))
        self.assertEqual(g.blocks, [[g.at(1, 1), g.at(2, 1), g.at(1, 2), g.at(2, 2)]])
        r = H.solve(g)
        self.assertEqual(r.rows(), ["000000", "022000", "022000", "000000"])
        self.assertEqual(kinds(r), [])

        # An explicit override withdraws the formation from solver and export.
        table["maps"] = {"SEA": {"tiles": {"1,1": "flat"}}}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "roles.json"
            p.write_text(json.dumps(table))
            override = H.RoleTable(p).grid(Maps, m)
        self.assertEqual(override.blocks, [])
        self.assertEqual(override.sources[override.at(1, 1)], "tile")

    def test_closed_rock_beside_a_land_face_has_its_own_shore(self):
        import patterns as P

        edges = P.MapEdges([(5, 4)], [])
        outlines = {
            (0, 1, 1): {"w", "s"},
            (0, 1, 2): {"w", "n"},
            (0, 2, 1): {"e", "s"},
            (0, 2, 2): {"e", "n"},
            (0, 3, 1): {"w", "s"},
            (0, 3, 2): {"w", "n"},
        }
        # The west face touches land. The four pieces to its east close
        # on all sides and touch only that face and water.
        (rock,) = P.formations(edges, outlines, lambda t: t[1] > 0, set())
        self.assertEqual(set(rock.tiers), {(2, 1), (2, 2), (3, 1), (3, 2)})
        self.assertIn("lip_w", rock.roles[2, 1])

        # An open side facing the cliff makes the outline ambiguous.
        outlines[0, 2, 1].add("w")
        (attached,) = P.formations(edges, outlines, lambda t: t[1] > 0, set())
        self.assertFalse(attached.tiers)

    def test_an_open_tile_is_walled_in_only_with_all_four_sides_blocked(self):
        import patterns as P
        import rom as R

        rows = ["#####", "#.#..", "#####"]
        blocks = [(1 if ch == "#" else 0) << 10 for row in rows for ch in row]
        m = R.StaticMap(0, 0, "ROCK", "", 0, 0, 5, 3, blocks, [0] * 15, 1, 2)
        self.assertTrue(P.walled_in(m, 1, 1))
        self.assertFalse(P.walled_in(m, 3, 1))  # open to the east
        self.assertFalse(P.walled_in(m, 4, 1))  # at the map's edge
        self.assertTrue(P.corner("corner_in_nw"))
        self.assertFalse(P.corner("face_s"))

    def test_enclosed_outline_is_a_ridge_even_on_a_map_filled_with_rock(self):
        import patterns as P

        pieces = {(2, 2): "corner_out_se", (3, 2): "corner_out_sw", (2, 3): "corner_out_ne", (3, 3): "corner_out_nw"}
        outlines = {(0, x, y): P.open_sides(pieces.get((x, y))) for x in range(6) for y in range(6)}
        (f,) = P.formations(P.MapEdges([(6, 6)], []), outlines, lambda t: False, set())
        self.assertEqual(len(f.groups), 1)
        self.assertEqual({t for t, tier in f.tiers.items() if tier}, set(pieces))
        r = H.solve(H.Grid(6, 6, [f.roles[t] for t in f.groups[0]], [False] * 36))
        self.assertEqual(r.height(2, 2) - r.height(1, 2), 2)

    def test_nested_rings_are_identical_when_split_across_an_offset_connection(self):
        import patterns as P

        # A 7x7 formation with four concentric outlines. The seam runs
        # between the summit and the third tier, one row lower on map B.
        def tier(x, y):
            return min(x, y, 6 - x, 6 - y)

        def tile(x, y):
            return (0, x, y) if x < 4 else (1, x - 4, y + 1)

        outlines = {
            tile(x, y): {d for d, (dx, dy) in P.SIDES.items() if tier(x, y) == tier(x + dx, y + dy)}
            for x in range(7)
            for y in range(7)
        }
        edges = P.MapEdges([(4, 7), (3, 8)], [H.Seam(0, 3, y, 1, 0, y + 1, H.E) for y in range(7)])
        forms = P.formations(edges, outlines, lambda t: True, set())
        for x in range(7):
            for y in range(7):
                i, a, b = tile(x, y)
                self.assertEqual(forms[i].tiers[a, b], tier(x, y))
                self.assertEqual(forms[i].cuts[a, b], 0)
        self.assertIn("lip_e", forms[0].roles[3, 3])
        self.assertNotIn("lip_w", forms[1].roles[0, 4])

    def test_water_comes_from_solved_shore_even_when_a_slice_has_no_water(self):
        import patterns as P
        from types import SimpleNamespace

        a, b = grid("~."), grid(".")
        a.formation.tiers[1, 0] = b.formation.tiers[0, 0] = 0
        edges = P.MapEdges([(2, 1), (1, 1)], [H.Seam(0, 1, 0, 1, 0, 0, H.E)])
        results = [
            SimpleNamespace(grid=a, height=lambda x, y: [5, 12][x]),
            SimpleNamespace(grid=b, height=lambda x, y: 10),
        ]
        self.assertEqual(P.water_levels(results, edges, {(0, 1): 2, (1, 0): -2}), [{(1, 0): 5}, {(0, 0): 3}])

    def test_a_rock_of_any_size_with_water_all_round_is_raised_whole(self):
        # a 3x3 rock (ids 0x10-0x18, its middle walkable) and a grey rock (0x20) touching it,
        # which counts as water; the same rock beside a beach ('.') stays as its tiles say
        import rom as R

        rows = ["~~~~~~~~~~~", "~abc~~~abc.", "~def~~~def.", "~ghiz~~ghi.", "~~~~~~~~~~~"]
        ids = {"~": 0x01, ".": 0x02, "z": 0x20, **{ch: 0x10 + i for i, ch in enumerate("abcdefghi")}}
        walk = set("~.e")
        blocks = [ids[ch] | ((0 if ch in walk else 1) << 10) for row in rows for ch in row]

        class Maps:
            class data:
                behavior_names, tile_classes, surfable = {}, {}, set()

                @staticmethod
                def tileset_name(addr):
                    return "gTileset_T"

            @staticmethod
            def classify(m, x, y):
                ch = rows[y][x]
                return R.SURFABLE if ch == "~" else R.BLOCKED if m.collision(x, y) else R.WALKABLE

        m = R.StaticMap(0, 0, "SEA", "", 0, 0, 11, 5, blocks, [0] * 55, 1, 2)
        table = {
            "behaviors": {},
            "tilesets": {"gTileset_T": {"0x010": "corner_out_se"}},
            "rocks": [{"pieces": {"gTileset_T": "10 11 12 13 14 15 16 17 18"}, "water": {"gTileset_T": "20"}}],
        }
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "roles.json"
            p.write_text(json.dumps(table))
            g = H.RoleTable(p).grid(Maps, m)
        self.assertEqual(g.roles[g.at(1, 1)], "lip_n+lip_w")
        self.assertEqual(g.roles[g.at(2, 1)], "lip_n")
        self.assertEqual(g.roles[g.at(2, 2)], "flat")
        self.assertEqual(g.roles[g.at(3, 3)], "lip_s+lip_e")
        self.assertEqual(g.sources[g.at(2, 2)], "rock")
        self.assertEqual(g.roles[g.at(7, 1)], "corner_out_se")  # the one by the beach keeps its tileset role
        self.assertEqual(len(g.blocks), 1)
        r = H.solve(g)
        for y in (1, 2, 3):  # a step up, all of it
            self.assertEqual(r.rows()[y][:5], "02220")
        self.assertEqual(r.rows()[0], "0" * 11)

    def test_a_rock_is_one_height_and_rocks_side_by_side_stay_apart(self):
        # a 5x5 rock in the sea (0x10, no outline role: it goes on every way) with shallow
        # water (behaviour 7, walkable) along its south side; two 2x2 rocks side by side
        # (outer corners 0x20-0x23, each with its edge toward the other), the second cut by
        # the map's east edge; and a 2x2 rock touching the first corner to corner
        import rom as R

        rows = [
            "~~~~~~~~~~~",
            "~rrrrr~abab",
            "~rrrrr~cdcd",
            "~rrrrr~~~~~",
            "~rrrrr~~~~~",
            "~rrrrr~~~~~",
            "ssssssab~~~",
            "~~~~~~cd~~~",
        ]
        walk = set("~s")
        ids = {"r": 0x10, "a": 0x20, "b": 0x21, "c": 0x22, "d": 0x23, "s": 0x02, "~": 0x01}
        blocks = [ids[ch] | ((0 if ch in walk else 1) << 10) for row in rows for ch in row]
        behaviors = [7 if ch == "s" else 0 for row in rows for ch in row]

        class Maps:
            class data:
                behavior_names, tile_classes, surfable = {7: "MB_SHALLOW_WATER"}, {}, set()

                @staticmethod
                def tileset_name(addr):
                    return "gTileset_T"

            @staticmethod
            def classify(m, x, y):
                ch = rows[y][x]
                return R.SURFABLE if ch == "~" else R.WALKABLE if ch == "s" else R.BLOCKED

        m = R.StaticMap(0, 0, "SEA", "", 0, 0, 11, 8, blocks, behaviors, 1, 2)
        table = {
            "behaviors": {},
            "tilesets": {"gTileset_T": {"0x020": "corner_out_se", "0x021": "corner_out_sw"}},
            "rocks": [
                {
                    "pieces": {"gTileset_T": "10 20-23"},
                    "water_behaviors": ["MB_SHALLOW_WATER"],
                    "roles": {"gTileset_T": {"0x022": "corner_out_ne", "0x023": "corner_out_nw"}},
                }
            ],
        }
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "roles.json"
            p.write_text(json.dumps(table))
            rt = H.RoleTable(p)
            g = rt.grid(Maps, m)
            groups = g.blocks
        self.assertEqual(sorted(len(grp) for grp in groups), [4, 4, 4, 25])
        self.assertEqual(g.roles[g.at(1, 1)], "lip_n+lip_w")
        self.assertEqual(g.roles[g.at(2, 2)], "flat")  # the middle: level with its edge
        self.assertEqual(g.roles[g.at(8, 1)], "lip_n+lip_e")  # its edge toward the rock beside it
        self.assertEqual(g.roles[g.at(9, 1)], "lip_n+lip_w")
        self.assertEqual(g.roles[g.at(10, 2)], "lip_s+lip_e")  # a lip at the map's edge too
        self.assertEqual(len(g.blocks), 4)
        r = H.solve(g)
        self.assertEqual([row[:7] for row in r.rows()[1:6]], ["0222220"] * 5)
        self.assertEqual([row[7:] for row in r.rows()[1:3]], ["2222", "2222"])
        self.assertEqual([row[6:8] for row in r.rows()[6:8]], ["22", "22"])

    def test_the_water_around_a_row_of_rocks_is_one_sea(self):
        # rocks touching corner to corner wall off a pool; the ground around each rock is
        # tied level, so the pool can't float to a level of its own
        legend = {**LEGEND, "o": (None, False), "~": ("water", True)}
        g = H.Grid.from_rows(["~~~~~", "~~~~~", "~~~~~"], legend)
        g.roles[g.at(2, 1)] = "lip_n+lip_e+lip_s+lip_w"
        g.blocks = [[g.at(2, 1)]]
        terms = H.pattern_level_terms(g)
        self.assertEqual(len(terms), 7)  # its ring of eight, tied to the first
        self.assertTrue(all(t.lo == t.hi == 0 and t.kind == "pattern.level" for t in terms))

    def test_unknown_role_is_an_error(self):
        with self.assertRaises(ValueError):
            H.role_claims("face_q")


def grid(*rows):
    return H.Grid.from_rows(list(rows), LEGEND)


def seams_between(a, b, d, ga, gb):
    """Seams along the whole shared edge of two grids, b lying `d` (S or E) of a."""
    if d == H.S:
        return [H.Seam(a, x, ga.h - 1, b, x, 0, H.S) for x in range(ga.w)]
    return [H.Seam(a, ga.w - 1, y, b, 0, y, H.E) for y in range(ga.h)]


class SeamTests(unittest.TestCase):
    def test_only_matching_water_cells_continue_over_a_seam(self):
        a, b = grid(".."), grid("..")
        a.water_cells = {0: (0, 0, 0), 1: (0, 1, 0)}
        b.water_cells = {0: (0, 0, 1), 1: (1, 1, 1)}
        terms = H.seam_terms([a, b], seams_between(0, 1, H.S, a, b))
        self.assertEqual([t.kind for _, t in terms], ["water.level", "flat"])

    def test_a_map_edge_is_a_lip_only_where_the_other_map_has_water(self):
        a, b = grid("nn"), grid(".~")
        a.sources = ["rock", "rock"]
        a.roles = ["lip_s", "lip_s"]
        b.wet_border = {1}
        terms = H.seam_terms([a, b], seams_between(0, 1, H.S, a, b))
        self.assertEqual([t.kind for s, t in terms if s.ax == 0], ["flat"])
        self.assertIn("lip", [t.kind for s, t in terms if s.ax == 1])

    def test_one_outcrop_crossing_a_connection(self):
        a, b = grid("~~", "~n", "~~"), grid("~~", "n~", "~~")
        for g, i in [(a, 3), (b, 2)]:
            g.sources = ["surfable"] * 6
            g.sources[i] = "rock"
            g.roles[i] = "lip_n+lip_s+lip_w+lip_e"
        (ra, rb), shifts, bends = H.solve_joined([a, b], seams_between(0, 1, H.E, a, b))
        self.assertEqual(bends, [])
        self.assertEqual(ra.height(1, 1), rb.height(0, 1) + shifts[0, 1])
        self.assertEqual(ra.height(1, 1), 2)

    def test_a_face_rises_onto_the_next_map(self):
        # the south face on the lower map's top row lifts the map above it a step
        top, bottom = grid("...", "..."), grid("^^^", "...")
        (rt, rb), shift, bends = H.solve_joined([top, bottom], seams_between(0, 1, H.S, top, bottom))
        self.assertEqual(rt.rows(), ["000", "000"])  # each map has its own scale
        self.assertEqual(rb.rows(), ["000", "000"])
        self.assertEqual(shift, {(0, 1): -2})  # the lower map, seen from the upper, is a step down
        self.assertEqual(bends, [])

    def test_maps_reshape_to_close_a_loop(self):
        # four maps in a ring; one has a ledge that only has to drop if the others say so.
        # Each map on its own drops it half a step; together they're level all round, so the
        # ledge gives way (a preference) instead of a seam between walkable tiles
        a, b = grid("...", "..."), grid("...", "...")
        c, d = grid("...", "vvv", "..."), grid("...", "...", "...")
        seams = (
            seams_between(0, 1, H.E, a, b)
            + seams_between(0, 2, H.S, a, c)
            + seams_between(1, 3, H.S, b, d)
            + seams_between(2, 3, H.E, c, d)
        )
        rs, shift, bends = H.solve_joined([a, b, c, d], seams)
        self.assertEqual(bends, [])
        self.assertEqual({h for r in rs for h in r.heights}, {0})
        self.assertEqual(set(shift.values()), {0})

    def test_a_loop_that_does_not_add_up(self):
        # three maps in a row whose seams each want a step up, and a fourth closing the loop
        # level: one scale can't hold it, pairwise shifts can
        a, b, c, d = (grid("...", "..."), grid("^^^", "..."), grid("...", "..."), grid("...", "..."))
        seams = (
            seams_between(0, 1, H.S, a, b)
            + seams_between(0, 2, H.E, a, c)
            + seams_between(2, 3, H.S, c, d)
            + seams_between(1, 3, H.E, b, d)
        )
        rs, shift, bends = H.solve_joined([a, b, c, d], seams)
        self.assertEqual(shift[(0, 1)], -2)
        self.assertEqual(shift[(0, 2)], 0)
        self.assertEqual(shift[(2, 3)], 0)

    def test_a_map_does_not_break_its_own_rules_to_fit(self):
        # the lower map's face says its top row is a step up; the map beside it says level.
        # The seam bends, not the face
        a, b = grid("...", "^^^", "..."), grid("...", "...", "...")
        (ra, rb), shift, bends = H.solve_joined([a, b], seams_between(0, 1, H.E, a, b))
        self.assertEqual(ra.bends, [])
        self.assertEqual(ra.rows()[0][0], "2")
        self.assertTrue(bends)


class ExportTests(unittest.TestCase):
    def test_surface_footprints_are_independent_of_walkability(self):
        import export as X

        self.assertEqual(X.surface_rows(grid(".T~v")), {})
        # T is blocked and has no role: unknown
        self.assertEqual(X.surface_rows(grid("n^c.", "[]TC")), {"surface_rows": ["2130", "1143"]})

    def test_seams_follow_connection_offsets(self):
        import export as X

        sizes = {"A": (4, 3), "B": (2, 2), "C": (3, 5)}
        conns = {
            "A": [{"direction": "down", "offset": 1, "map": "B"}, {"direction": "right", "offset": -2, "map": "C"}],
            "B": [{"direction": "up", "offset": -1, "map": "A"}],
            "C": [{"direction": "left", "offset": 2, "map": "A"}],
        }
        got = {(s.a, s.ax, s.ay, s.b, s.bx, s.by, s.d) for s in X.seams(["A", "B", "C"], sizes, conns)}
        # B starts at A's x 1, below A's bottom row; C starts 2 rows above A's top: A's y 0 is C's y 2
        self.assertEqual(
            got,
            {
                (0, 1, 2, 1, 0, 0, "S"),
                (0, 2, 2, 1, 1, 0, "S"),
                (0, 3, 0, 2, 0, 2, "E"),
                (0, 3, 1, 2, 0, 3, "E"),
                (0, 3, 2, 2, 0, 4, "E"),
            },
        )


class SolutionsTests(unittest.TestCase):
    """Solutions kept between exports (heights.SOLUTIONS)."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(setattr, H, "SOLUTIONS", None)
        H.SOLUTIONS = Path(folder.name)

    def test_the_same_problem_is_solved_once(self):
        first = solve("...", "^^^", "...").heights
        with unittest.mock.patch("scipy.optimize.linprog", side_effect=AssertionError("solved again")):
            self.assertEqual(solve("...", "^^^", "...").heights, first)

    def test_another_problem_is_not_mistaken_for_it(self):
        cliff = solve("...", "^^^", "...").heights
        self.assertNotEqual(solve("...", "...", "...").heights, cliff)
        H.SOLUTIONS = None
        self.assertEqual(solve("...", "^^^", "...").heights, cliff)


if __name__ == "__main__":
    unittest.main()
