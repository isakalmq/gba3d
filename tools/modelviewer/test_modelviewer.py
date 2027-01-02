"""The model viewer's tests: what the catalogue counts and what the page draws from the ROM, against
the decomp that `make rom` built (its map.json files and sprite sheets), and the comments' export."""

from __future__ import annotations

import base64
import collections
import itertools
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from tools.modelviewer.catalogue import ROOT, Catalogue, GameData
from tools.modelviewer.catalogue import title as titled

HERE = Path(__file__).resolve().parent
ROM = Path(os.environ.get("EMERALD_ROM", ROOT / "build/emerald.gba"))
DECOMP = ROOT / "build/rom-src/pokeemerald"
SHEETS = DECOMP / "graphics/object_events/pics/people"


def upper(name: str) -> str:
    return name.removeprefix("OBJ_EVENT_GFX_")


class CatalogueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = json.loads(json.dumps(Catalogue(ROM).json()))
        cls.items = {i["id"]: i for i in cls.site["items"]}
        # every map of the decomp; a clone is someone of the map next to it
        cls.maps = [json.loads(p.read_text(encoding="utf-8")) for p in DECOMP.glob("data/maps/*/map.json")]
        by_name = {m["name"]: m for m in cls.maps}
        cls.events = [
            (m["id"].removeprefix("MAP_"), upper(e["graphics_id"]), e["x"], e["y"])
            for m in cls.maps
            for e in by_name[m.get("shared_events_map", m["name"])].get("object_events") or []
            if e.get("type", "object") != "clone"
        ]

    def ask(self, *requests) -> list:
        command = ["node", str(HERE / "draw.mjs"), str(ROM), json.dumps(self.site["rom"])]
        done = subprocess.run(command, input=json.dumps(requests), capture_output=True, text=True, check=True)
        return json.loads(done.stdout)

    def draw(self, *requests) -> list[Image.Image]:
        return [Image.frombytes("RGBA", (w, h), base64.b64decode(data)) for w, h, data in self.ask(*requests)]

    def test_people_are_counted_as_the_maps_have_them(self):
        times = collections.Counter(gfx for _, gfx, _, _ in self.events)
        listed = [i for i in self.items.values() if "gfx" in i and i["id"] != "BERRY_TREE"]
        self.assertGreater(len(listed), 100)
        for item in listed:
            with self.subTest(item["id"]):
                self.assertEqual(item["count"], times[item["id"]])

    def test_places_are_where_the_maps_put_them(self):
        nurse = self.items["NURSE"]
        there = {(name, x, y) for name, gfx, x, y in self.events if gfx == "NURSE"}
        self.assertEqual(len(nurse["places"]), nurse["maps"])
        for index, x, y, _, _, _ in nurse["places"]:
            self.assertIn((self.site["maps"][index][0], x, y), there)

    def test_each_map_has_its_own_count(self):
        times = collections.Counter((name, gfx) for name, gfx, _, _ in self.events)
        for gfx in ("ITEM_BALL", "HIKER", "WOMAN_3"):
            for index, *_, count in self.items[gfx]["places"]:
                name = self.site["maps"][index][0]
                with self.subTest(gfx, map=name):
                    self.assertEqual(count, times[name, gfx])

    def test_locations_are_the_maps_sections(self):
        sections = {m["id"].removeprefix("MAP_"): m["region_map_section"].removeprefix("MAPSEC_") for m in self.maps}
        named = {name: section for name, _, section, _, _ in self.site["maps"]}
        for name in ("OLDALE_TOWN", "OLDALE_TOWN_MART", "ROUTE104_MR_BRINEYS_HOUSE", "GRANITE_CAVE_1F"):
            self.assertEqual(named[name].upper().replace(" ", "_"), sections[name])

    def test_a_pokemon_center_for_every_way_into_one(self):
        doors = {
            m["id"]
            for m in self.maps
            if m["map_type"] in ("MAP_TYPE_TOWN", "MAP_TYPE_CITY", "MAP_TYPE_ROUTE")
            for w in m["warp_events"] or []
            if w["dest_map"].endswith("_POKEMON_CENTER_1F")
        }
        self.assertEqual(self.items["pokemon_center"]["count"], len(doors))

    def test_no_picture_of_the_game_is_in_the_site(self):
        self.assertEqual(set(self.site["rom"]), {"code", "sprites", "palettes"})

    def test_sprites_are_the_sheets_first_frames(self):
        ways = ["south", "north", "west"]  # a sheet's first three frames
        names = ["NURSE", "HIKER", "TWIN", "FAT_MAN", "SAILOR"]
        drawn = iter(self.draw(*[["sprite", self.items[n]["gfx"], way] for n in names for way in ways]))
        for name in names:
            sheet = Image.open(SHEETS / f"{name.lower()}.png")
            self.assertEqual(sheet.mode, "P")
            for frame, way in enumerate(ways):
                with self.subTest(name, way=way):
                    got = next(drawn)
                    w, h = got.size
                    want = sheet.crop((frame * w, 0, (frame + 1) * w, h))
                    shades, rgba = want.tobytes(), got.tobytes()
                    self.assertEqual([a == 0 for a in rgba[3::4]], [p == 0 for p in shades])
                    # each of the sheet's colours is one colour of the picture, and the other way round
                    pairs = {(p, q) for p, q in zip(shades, itertools.batched(rgba, 4), strict=True) if p}
                    self.assertEqual(len(pairs), len({p for p, _ in pairs}))

    def test_maps_are_drawn_as_the_map_viewer_draws_them(self):
        from rom import RomMaps

        maps = RomMaps(ROM.read_bytes(), GameData())
        found = {name: (group, num) for group, num, name in maps.list()}
        for name in ("OLDALE_TOWN", "LITTLEROOT_TOWN_BRENDANS_HOUSE_1F"):
            with self.subTest(name):
                width, height, rgba = maps.render(maps.read(*found[name]))
                layout = next(m[1] for m in self.site["maps"] if m[0] == name)
                (got,) = self.draw(["map", layout, 0, 0, width // 16, height // 16])
                self.assertEqual(got.tobytes(), bytes(rgba))

    def test_map_pages_read_the_maps_as_the_bridge_does(self):
        from rom import RomMaps

        maps = RomMaps(ROM.read_bytes(), GameData())
        read = {name: maps.read(group, num) for group, num, name in maps.list()}
        ids = {name: maps.metatile_ids(m) for name, m in read.items()}
        asked = [["layout", at, ids[name]] for name, at, *_ in self.site["maps"]]
        for (name, *_), (blocks, attributes) in zip(self.site["maps"], self.ask(*asked), strict=True):
            with self.subTest(name):
                m = read[name]
                self.assertEqual(blocks, m.blocks)
                self.assertEqual(attributes, [maps.attribute(m, i) for i in ids[name]])

        oldale, layout = read["OLDALE_TOWN"], next(m[1] for m in self.site["maps"] if m[0] == "OLDALE_TOWN")
        (got,) = self.draw(["sheet", layout, ids["OLDALE_TOWN"], 16])
        width, height, rgba = maps.render_sheet(oldale, ids["OLDALE_TOWN"])
        self.assertEqual(got.size, (width, height))
        # past the last metatile the page leaves it empty, the map viewer paints it dark
        whole = len(ids["OLDALE_TOWN"]) // 16 * 16 * width * 4
        self.assertEqual(got.tobytes()[:whole], rgba[:whole])

    def test_published_map_pages_leave_the_games_data_out(self):
        import published

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.assertEqual(published.write(ROM, out, out / "none", ["OLDALE_TOWN"], 1), 1)
            self.assertEqual([p.name for p in out.rglob("*.png")], [])
            text = (out / "maps/0_10.html").read_text(encoding="utf-8")
            page = json.loads(text[text.index("window.MAP = ") + 13 : text.index(";</script>")])
            self.assertFalse({"metatile", "elevation", "collision", "behavior", "image"} & set(page))
            self.assertEqual(set(page["sheet"]), {"cols", "ids"})
            self.assertEqual(page["layout"], next(m[1] for m in self.site["maps"] if m[0] == "OLDALE_TOWN"))
            self.assertEqual(len(page["height"]["role"]), 20 * 20)

    def test_map_renders_that_look_the_same_are_packed_once(self):
        import published
        from PIL import features

        if not features.check("avif"):
            self.skipTest("Pillow without AVIF")
        with tempfile.TemporaryDirectory() as tmp:
            renders, out = Path(tmp) / "renders", Path(tmp) / "out"
            for folder in (renders, out):
                folder.mkdir()
            (out / "old.avif").touch()
            for stem, colour in (("1_0", "red"), ("1_1", "red"), ("1_2", "blue")):
                Image.new("RGB", (32, 32), colour).save(renders / f"{stem}_game.png")
                info = {"views": [{"view": "game", "image": f"{stem}_game.png"}]}
                (renders / f"{stem}.json").write_text(json.dumps(info), encoding="utf-8")
            packed = published.pack_renders(renders, out, ["1_0", "1_1", "1_2", "1_3"], 1, whole=True)
            images = [packed[stem]["views"][0]["image"] for stem in ("1_0", "1_1", "1_2")]
            self.assertEqual(images[0], images[1])
            self.assertNotEqual(images[0], images[2])
            self.assertEqual({f"../3d/{p.name}" for p in out.iterdir()}, set(images))
            self.assertNotIn("1_3", packed)

    def test_names_read_well(self):
        self.assertEqual(titled("SWIMMER_F"), "Swimmer (female)")
        self.assertEqual(titled("BRENDAN_NORMAL"), "Brendan")


class PageTests(unittest.TestCase):
    def test_comments(self):
        done = subprocess.run(
            ["node", "--test", str(HERE / "comments.test.mjs")], capture_output=True, text=True, check=False
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
