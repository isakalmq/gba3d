"""Run: python3 -m unittest discover -s tools/mapviewer   (EMERALD_ROM=... adds a real-ROM check)"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_rom
import mapviewer
import rom as R


def fake() -> R.RomMaps:
    return R.RomMaps(fake_rom.build())


class MapViewerTests(unittest.TestCase):
    def test_lists_and_reads(self):
        maps = fake()
        self.assertEqual([m[2] for m in maps.list()], ["PETALBURG_CITY", "SLATEPORT_CITY"])
        m = maps.read(0, 0)
        self.assertEqual((m.width, m.height), (24, 16))
        self.assertEqual(m.metatile(0, 0), 2)
        self.assertEqual(m.collision(0, 0), 1)
        self.assertEqual(m.elevation(11, 4), 4)
        self.assertEqual(m.behavior(3, 3), maps.data.behavior_ids["MB_TALL_GRASS"])
        self.assertIsNone(maps.read(1, 0))

    def test_classifies_walkability(self):
        maps = fake()
        m = maps.read(0, 0)
        self.assertEqual(maps.classify(m, 0, 0), R.BLOCKED)
        self.assertEqual(maps.classify(m, 1, 1), R.WALKABLE)
        self.assertEqual(maps.classify(m, 16, 5), R.SURFABLE)
        self.assertEqual(maps.classify(m, 11, 9), R.LEDGE)

    def test_ledges_with_the_collision_bit_are_ledges(self):
        # the real maps set the collision bit on ledge tiles (Route 114)
        maps = fake()
        m = maps.read(0, 0)
        i = 9 * m.width + 11
        m.blocks[i] |= R.COLLISION_MASK
        self.assertEqual(maps.classify(m, 11, 9), R.LEDGE)

    def test_names_tilesets(self):
        d = R.GameData()
        self.assertEqual(d.tileset_name(d.sym["gTileset_General"]), "gTileset_General")
        self.assertGreater(len([n for n in d._tileset_names.values() if n.startswith("gTileset_")]), 50)
        self.assertEqual(d.tileset_name(0x08494000), "0x08494000")  # the fake ROM's: no symbol

    def test_rejects_other_games(self):
        rom = bytearray(fake_rom.build())
        rom[R.GameData().sym["RomHeaderGameCode"] - R.BASE] = ord("X")
        with self.assertRaises(ValueError):
            R.RomMaps(bytes(rom))

    def test_renders_graphics(self):
        maps = fake()
        w, h, rgba = maps.render(maps.read(0, 0))
        self.assertEqual((w, h), (24 * 16, 16 * 16))

        def at(tx, ty):
            o = (ty * 16 * w + tx * 16 + 8) * 4
            return rgba[o : o + 3]

        self.assertNotEqual(at(1, 1), at(16, 5))
        self.assertEqual(at(1, 1), at(2, 10))

    def test_metatile_sheet(self):
        maps = fake()
        m = maps.read(0, 0)
        ids = maps.metatile_ids(m)
        self.assertEqual(ids, [0, 1, 2, 3, 4, 5])  # the fake tileset defines six metatiles
        w, h, _ = maps.render_sheet(m, ids)
        self.assertEqual((w, h), (16 * 16, 16))
        self.assertEqual(maps.attribute(m, 4) & 0xFF, maps.data.behavior_ids["MB_TALL_GRASS"])

    def test_png(self):
        data = R.png(2, 2, bytes(16))
        self.assertTrue(data.startswith(b"\x89PNG"))
        self.assertTrue(data.endswith(b"IEND\xaeB`\x82"))

    def test_writes_a_static_site(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.assertEqual(mapviewer.write_site(fake(), out, ["SLATEPORT_CITY"]), 1)
            for f in (
                "index.html",
                "maps.js",
                "viewer.js",
                "viewer.css",
                "maps/0_1.html",
                "maps/0_1.png",
                "maps/0_1_metatiles.png",
            ):
                self.assertTrue((out / f).exists(), f)
            self.assertFalse((out / "maps/0_0.html").exists())
            self.assertIn('"name":"SLATEPORT_CITY"', (out / "maps/0_1.html").read_text())
            # the metatile search's index: each map's tilesets and the metatiles it uses
            import json

            site = json.loads((out / "maps.js").read_text().removeprefix("window.SITE = ").rstrip().rstrip(";"))
            (entry,) = site["maps"]
            self.assertEqual(entry["u"], [2, 3])  # the room: walls and floor
            # a sample place for each: a wall (blocked) and the floor furthest from the edges
            self.assertEqual([a & 1 for a in entry["at"]], [1, 0])
            self.assertEqual(divmod(entry["at"][1] >> 1, 10), (2, 2))
            self.assertEqual(len(entry["t"]), 2)
            self.assertTrue(all(0 <= t < len(site["tilesets"]) for t in entry["t"]))
            # for editing roles: the table as built and the role names
            self.assertEqual(site["roles"]["file"], "roles_bpee.json")
            self.assertIn("tilesets", site["roles"]["table"])
            self.assertIn("corner_out_nw", site["roles"]["names"])
            with self.assertRaises(ValueError):
                mapviewer.write_site(fake(), out, ["NOWHERE"])

    def test_outdoor_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.assertEqual(mapviewer.write_site(fake(), out, outdoor=True, heights=False), 1)
            self.assertTrue((out / "maps/0_0.html").exists())  # the town (a city)
            self.assertFalse((out / "maps/0_1.html").exists())  # the room (indoor)
            self.assertEqual(mapviewer.write_site(fake(), out, heights=False), 2)

    def test_pages_carry_height_roles(self):
        import json

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            mapviewer.write_site(fake(), out, ["PETALBURG_CITY"])
            text = (out / "maps/0_0.html").read_text()
            page = json.loads(
                text[text.index("window.MAP = ") + 13 : text.index(';</script>\n<script src="../viewer.js')]
            )
            ht = page["height"]
            self.assertEqual(len(ht["role"]), 24 * 16)
            self.assertEqual(ht["roles"][ht["role"][9 * 24 + 11]], "ledge_s")
            self.assertEqual(ht["sources"][ht["source"][9 * 24 + 11]], "behavior")
            self.assertEqual(ht["roles"][ht["role"][0]], "")  # a wall: unknown
            try:
                import scipy  # noqa: F401
            except ImportError:
                self.assertIn("note", ht)
                return
            self.assertEqual(len(ht["h"]), 24 * 16)
            self.assertEqual({b[4] for b in ht["bends"]}, {"ledge.prefer"})  # the ledge can be walked around
            mapviewer.write_site(fake(), out, ["PETALBURG_CITY"], heights=False)
            self.assertIn('"height":null', (out / "maps/0_0.html").read_text())

    def test_pages_show_3d_renders_when_there_are_any(self):
        import json

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            mapviewer.write_site(fake(), out, ["PETALBURG_CITY"], heights=False)
            self.assertIn('"render3d":null', (out / "maps/0_0.html").read_text())
            # what the client's renderer writes (client/src/map_renderer.hpp)
            (out / "3d").mkdir()
            (out / "3d/0_0.json").write_text(
                json.dumps(
                    {
                        "group": 0,
                        "num": 0,
                        "name": "PETALBURG_CITY",
                        "width": 24,
                        "height": 16,
                        "ground": [0] * 24 * 16,
                        "views": [
                            {
                                "view": "se",
                                "image": "0_0_se.png",
                                "width": 10,
                                "height": 5,
                                "scale": 24,
                                "origin": [0, 0, 0],
                                "right": [1, 0, 0],
                                "down": [0, 0, 1],
                            }
                        ],
                    }
                )
            )
            mapviewer.write_site(fake(), out, ["PETALBURG_CITY"], heights=False)
            text = (out / "maps/0_0.html").read_text()
            page = json.loads(
                text[text.index("window.MAP = ") + 13 : text.index(';</script>\n<script src="../viewer.js')]
            )
            self.assertEqual(page["render3d"]["views"][0]["image"], "../3d/0_0_se.png")  # from the page
            self.assertEqual(len(page["render3d"]["ground"]), 24 * 16)

    def test_chooses_maps_by_name_or_number(self):
        names = lambda sel, outdoor=False: [m[2] for m in mapviewer.chosen_maps(fake(), sel, outdoor)]  # noqa: E731
        self.assertEqual(names(["0.1"]), ["SLATEPORT_CITY"])
        self.assertEqual(names(["petalburg_city"]), ["PETALBURG_CITY"])
        self.assertEqual(names([], outdoor=True), ["PETALBURG_CITY"])
        with self.assertRaises(ValueError):
            names(["NOWHERE"])

    @unittest.skipUnless(os.environ.get("EMERALD_ROM"), "EMERALD_ROM not set")
    def test_real_rom_maps_all_read(self):
        maps = R.RomMaps(Path(os.environ["EMERALD_ROM"]).read_bytes())
        listed = maps.list()
        self.assertIn("LITTLEROOT_TOWN", [m[2] for m in listed])
        for g, n, name in listed:
            m = maps.read(g, n)
            self.assertIsNotNone(m, name)
            self.assertEqual(maps.render(m)[0], m.width * 16)


if __name__ == "__main__":
    unittest.main()
