"""The model viewer's tests: what the catalogue counts and what the page draws from the ROM, against
the decomp that `make rom` built (its map.json files and sprite sheets), and the comments' export."""

from __future__ import annotations

import base64
import collections
import itertools
import json
import os
import subprocess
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

    def draw(self, *requests) -> list[Image.Image]:
        command = ["node", str(HERE / "draw.mjs"), str(ROM), json.dumps(self.site["rom"])]
        done = subprocess.run(command, input=json.dumps(requests), capture_output=True, text=True, check=True)
        return [Image.frombytes("RGBA", (w, h), base64.b64decode(data)) for w, h, data in json.loads(done.stdout)]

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
        for index, x, y, _, _ in nurse["places"]:
            self.assertIn((self.site["maps"][index][0], x, y), there)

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
        for item in self.site["items"]:
            self.assertLessEqual(len(item["places"]), 8)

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
                layout = next(at for n, at in self.site["maps"] if n == name)
                (got,) = self.draw(["map", layout, 0, 0, width // 16, height // 16])
                self.assertEqual(got.tobytes(), bytes(rgba))

    def test_names_read_well(self):
        self.assertEqual(titled("SWIMMER_F"), "Swimmer (female)")
        self.assertEqual(titled("BRENDAN_NORMAL"), "Brendan")


class PageTests(unittest.TestCase):
    def test_comments(self):
        done = subprocess.run(
            ["node", "--test", str(HERE / "comments.test.mjs")], capture_output=True, text=True, check=False
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
