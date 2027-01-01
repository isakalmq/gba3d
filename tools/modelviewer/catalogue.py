"""What the model viewer lists: every person, object and piece of furniture that has a 3D model (or
still lacks one), the model's file, and where the game has it, counted over all its maps.

Objects come from the bridge (gba3d-data objects), people from the maps' object events in the ROM
and furniture from the room files (godot/assets/interior/rooms). The catalogue holds no graphics:
only ids, coordinates and ROM addresses, from which the page draws the original from the user's
own ROM (web/rom.js)."""

from __future__ import annotations

import itertools
import json
import math
import re
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools/mapviewer"))
import bridge  # noqa: E402
from check_blender_exports import read_glb  # noqa: E402
from rom import GameData, Rom  # noqa: E402

ASSETS = ROOT / "godot/assets"
DATA = ROOT / "native/data"
EXAMPLES = 8  # places shown of each thing, every one on another map while there are enough
GENERATED = "characters/generated/"
# the look of the player's own sprites comes from the state they are in, not from a look of their own
PLAYER_STATES = ("BRENDAN_", "MAY_", "RIVAL_")
# OBJ_EVENT_PAL_TAG_NPC_1 and PALSLOT_NPC_1: the first of the four palettes people and plants share
FIRST_PALETTE_TAG, FIRST_PALETTE_SLOT = 0x1103, 2
OBJECT_EVENT_BYTES, CLONE = 0x18, 255


@dataclass
class Place:
    """Where the game has a thing: a map (an index into Catalogue.maps) and its tiles there."""

    map: int
    x: int
    y: int
    w: int = 1
    h: int = 1


@dataclass
class Item:
    id: str
    group: str  # people, objects, furniture or other
    name: str
    variants: list[dict] = field(default_factory=list)  # its models (Models.variant); none: not modelled yet
    places: list[Place] = field(default_factory=list)
    gfx: int | None = None  # its sprite's graphics id
    person: dict | None = None  # how the client sizes and colours a character's model (looks_<game>.json)
    note: str = ""

    def json(self) -> dict:
        out = {"id": self.id, "group": self.group, "name": self.name, "variants": self.variants}
        out["count"] = len(self.places)
        out["maps"] = len({p.map for p in self.places})
        out["places"] = [[p.map, p.x, p.y, p.w, p.h] for p in spread(self.places)]
        for key in ("gfx", "person", "note"):
            if value := getattr(self, key):
                out[key] = value
        if self.gfx is not None:
            out["gfx"] = self.gfx
        return out


def spread(places: list[Place]) -> list[Place]:
    """A few of the places, from as many maps as there are: the first of each map, then the second..."""
    by_map: dict[int, list[Place]] = {}
    for p in places:
        by_map.setdefault(p.map, []).append(p)
    rounds = itertools.zip_longest(*by_map.values())
    return list(itertools.islice((p for r in rounds for p in r if p), EXAMPLES))


def title(name: str) -> str:
    """What SWIMMER_F is called on the page: Swimmer (female)."""
    words = name.removesuffix("_NORMAL").replace("_", " ").capitalize()
    return re.sub(r" ([mf])$", lambda sex: " (male)" if sex[1] == "m" else " (female)", words)


class Models:
    """The .glb files under godot/assets, by their path without the ending."""

    def __init__(self):
        self.docs = {
            p.relative_to(ASSETS).with_suffix("").as_posix(): read_glb(p)[0] for p in sorted(ASSETS.rglob("*.glb"))
        }
        self.used: set[str] = set()

    def meshes(self, model: str) -> list[str]:
        """The nodes that have a mesh, in the order the client's find_mesh meets them."""
        doc = self.docs[model]
        found = []

        def visit(i: int) -> None:
            node = doc["nodes"][i]
            if "mesh" in node:
                found.append(node.get("name", ""))
            for child in node.get("children", []):
                visit(child)

        for root in doc["scenes"][doc.get("scene", 0)]["nodes"]:
            visit(root)
        return found

    def variant(self, label: str, name: str, **how) -> dict | None:
        """One way to show an item: a whole model, one mesh of it (`name` is "file#mesh"), or its
        pieces side by side (pieces=True). None when the kits have no such model."""
        model, _, mesh = name.partition("#")
        if model not in self.docs or (mesh and mesh not in self.meshes(model)):
            return None
        self.used.add(model)
        out = {"label": label, "model": model, **how}
        if mesh:
            out["mesh"] = mesh
        return out

    def prop(self, label: str, name: str) -> dict | None:
        """A prop: the client draws the named mesh, or the first one of the file."""
        if "#" not in name and len(meshes := self.meshes(name) if name in self.docs else []) > 1:
            name += "#" + meshes[0]
        return self.variant(label, name)

    def bounds(self, model: str) -> tuple[list[float], list[float]]:
        """The corners of the box round a model of unskinned meshes."""
        doc = self.docs[model]
        low, high = [math.inf] * 3, [-math.inf] * 3

        def visit(i: int, parent) -> None:
            node = doc["nodes"][i]
            at = compose(parent, node)
            for primitive in doc["meshes"][node["mesh"]]["primitives"] if "mesh" in node else []:
                box = doc["accessors"][primitive["attributes"]["POSITION"]]
                for corner in itertools.product(*zip(box["min"], box["max"])):
                    for k, v in enumerate(apply(at, corner)):
                        low[k], high[k] = min(low[k], v), max(high[k], v)
            for child in node.get("children", []):
                visit(child, at)

        for root in doc["scenes"][doc.get("scene", 0)]["nodes"]:
            visit(root, ([1, 0, 0, 0, 1, 0, 0, 0, 1], [0, 0, 0]))
        return low, high


def apply(at, p):
    m, t = at
    return [sum(m[3 * r + c] * p[c] for c in range(3)) + t[r] for r in range(3)]


def compose(parent, node: dict):
    """A glTF node's transform (rotation, scale, translation) in its parent's."""
    if "matrix" in node:
        k = node["matrix"]  # column by column
        local, move = [k[4 * c + r] for r in range(3) for c in range(3)], k[12:15]
    else:
        x, y, z, w = node.get("rotation", [0, 0, 0, 1])
        turn = [
            *(1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)),
            *(2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)),
            *(2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)),
        ]
        scale = node.get("scale", [1, 1, 1])
        local, move = (
            [turn[3 * r + c] * scale[c] for r in range(3) for c in range(3)],
            node.get("translation", [0, 0, 0]),
        )
    m = parent[0]
    joined = [sum(m[3 * r + k] * local[3 * k + c] for k in range(3)) for r in range(3) for c in range(3)]
    return joined, apply(parent, move)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class Catalogue:
    def __init__(self, rom_path: Path):
        self.data = GameData()
        self.rom = Rom(rom_path.read_bytes())
        self.gfx: dict[str, int] = read_json(DATA / "bpee.json")["object_gfx"]
        self.looks = read_json(ASSETS / "characters/looks_bpee.json")
        self.types = read_json(DATA / "object_types.json")["types"]
        self.maps = bridge.objects(rom_path)["maps"]
        self.models = Models()
        self.rooms = {p.stem: read_json(p) for p in sorted((ASSETS / "interior/rooms").glob("*.json"))}

    def json(self) -> dict:
        items = self.people() + self.objects() + self.furniture()
        items += self.others()  # last: what none of those use
        return {
            "maps": [[m["name"], m["layout"]] for m in self.maps],
            "rom": {
                "code": self.data.game_code,
                "sprites": self.data.sym["gObjectEventGraphicsInfoPointers"],
                "palettes": self.data.sym["sObjectEventSpritePalettes"],
            },
            "items": [i.json() for i in items],
        }

    # -- people, and the things the game draws as sprites --

    def sprite_places(self) -> dict[int, list[Place]]:
        """Where each sprite stands when its map loads, by graphics id (MapEvents.objectEvents)."""
        places: dict[int, list[Place]] = {}
        groups = self.data.sym["gMapGroups"]
        for index, m in enumerate(self.maps):
            header = self.rom.u32(self.rom.u32(groups + 4 * m["group"]) + 4 * m["num"])
            events = self.rom.u32(header + 4)
            first = self.rom.u32(events + 4)
            for i in range(self.rom.u8(events)):
                at = first + i * OBJECT_EVENT_BYTES
                if self.rom.u8(at + 2) == CLONE:  # someone of the map next to it
                    continue
                x, y = struct.unpack("<hh", struct.pack("<I", self.rom.u32(at + 4)))
                places.setdefault(self.rom.u8(at + 1), []).append(Place(index, x, y))
        return places

    def inanimate(self, gfx: int) -> bool:
        """ObjectEventGraphicsInfo.inanimate: a boulder or a doll, not someone."""
        info = self.rom.u32(self.data.sym["gObjectEventGraphicsInfoPointers"] + 4 * gfx)
        return bool(self.rom.u8(info + 0x0C) & 0x40)

    def people(self) -> list[Item]:
        places = self.sprite_places()
        out = []
        for name, gfx in self.gfx.items():
            look = self.looks["looks"].get(name)
            item = Item(name, "people", title(name), gfx=gfx, places=places.get(gfx, []))
            if self.inanimate(gfx):
                item.group = "objects"
            if name.startswith("BERRY_TREE"):
                if name != "BERRY_TREE":  # the same tree's other pictures
                    continue
                item.group, item.variants = "objects", self.berry_trees()
            elif look:
                item.note = look.get("note", "")
                self.dress(item, look)
            elif name.startswith(PLAYER_STATES) or not item.places:
                continue
            out.append(item)
        return out

    def dress(self, item: Item, look: dict) -> None:
        model = look["model"]
        if look.get("still"):
            item.group = "objects"
            item.variants = [v for v in [self.models.variant("Model", model)] if v]
            return
        if "/" not in model:
            model = "quaternius_characters/" + model
        variant = self.models.variant("Model", model)
        item.variants = [variant] if variant else []
        palette = self.looks["palette"]
        item.person = {
            "height": look.get("height", 1.5),
            "width": look.get("width", 1),
            "colours": {k: "#" + palette.get(c, c).lstrip("#") for k, c in look.get("colours", {}).items()},
        }
        if mount := look.get("mount"):
            self.models.used.add(mount)
            item.person["mount"] = mount
        if item.id in self.looks["player"]:
            item.person["player"] = True

    def berry_trees(self) -> list[dict]:
        """A tree of each kind with its berries, and as it grows, each with the sprite it has then."""
        plants = read_json(DATA / "bpee.json")["plants"]
        slots = self.data.sym["gBerryTreePaletteSlotTablePointers"]
        out = []
        for grown in reversed(range(len(plants["stages"]))):
            stage = plants["stages"][grown]
            model = self.looks["plants"][stage]
            for kind, (name, images) in enumerate(plants["images"].items()):
                label = f"{title(name)}, {stage}"
                if "{kind}" not in model:  # as yet they all look the same
                    if kind:
                        break
                    label = title(stage)
                variant = self.models.variant(label, model.replace("{kind}", name))
                if not variant:
                    continue
                size = "EARLY" if grown < 2 else "LATE"
                slot = self.rom.u8(self.rom.u32(slots + 4 * kind) + grown)
                variant["sprite"] = {
                    "gfx": self.gfx[f"BERRY_TREE_{size}_STAGES"],
                    "images": images,
                    "anim": grown,
                    "palette": FIRST_PALETTE_TAG + slot - FIRST_PALETTE_SLOT,
                }
                out.append(variant)
        return out

    # -- objects drawn into the maps' metatiles --

    def objects(self) -> list[Item]:
        places: dict[str, list[Place]] = {}
        pieces: dict[str, list[str]] = {}
        for index, m in enumerate(self.maps):
            if m["name"] in self.rooms:  # the room's own furniture is drawn instead
                continue
            for o in m["objects"]:
                if self.types[o["type"]].get("identified") is False:
                    continue  # blocked tiles nobody has named: mostly the walls of caves and the sea floor
                places.setdefault(o["type"], []).append(Place(index, o["x"], o["y"], o["width"], o["height"]))
                if o["piece"] not in pieces.setdefault(o["type"], []):
                    pieces[o["type"]].append(o["piece"])
        out = []
        for name, kind in self.types.items():
            if kind.get("model") == "nothing" or name not in places:
                continue
            out.append(
                Item(
                    name,
                    "objects",
                    kind["label"],
                    self.object_variants(kind.get("model"), sorted(pieces[name])),
                    places[name],
                )
            )
        return out

    def object_variants(self, model: dict | None, pieces: list[str]) -> list[dict]:
        if not model:
            return []
        if "scene" in model:
            found = [self.models.variant("Model", model["scene"])]
        elif "props" in model:
            found = self.props(model["props"], [p for p in pieces if p])
        elif "heap" in model:
            found = [self.models.prop("Model", model["heap"])]
        else:
            kit = next(model[k] for k in ("kit", "planks", "logs") if k in model)
            found = [self.models.variant("All pieces", kit, pieces=True)]
            found += [self.models.variant(title(m), f"{kit}#{m}") for m in self.models.meshes(kit)]
        return [v for v in found if v]

    def props(self, props: list[str], pieces: list[str]) -> list[dict | None]:
        """A prop has a mesh for each of the type's named pieces, or else there are a few to choose from."""
        if pieces:
            return [self.models.variant(title(p), f"{props[0]}#{p}") for p in pieces]
        if len(props) == 1:
            return [self.models.prop("Model", props[0])]
        return [self.models.prop(f"Model {i}", p) for i, p in enumerate(props, 1)]

    # -- the furniture of modelled rooms --

    def furniture(self) -> list[Item]:
        index = {m["name"]: i for i, m in enumerate(self.maps)}
        items: dict[str, Item] = {}
        for room, file in self.rooms.items():
            for piece in file["pieces"]:
                name = piece["name"]
                if name not in items:
                    variant = self.models.variant("Model", f"interior/{name}")
                    items[name] = Item(name, "furniture", title(name), [variant] if variant else [])
                m = self.maps[index[room]]
                items[name].places.append(self.drawn_at(index[room], m, piece))
        return list(items.values())

    def drawn_at(self, index: int, m: dict, piece: dict) -> Place:
        """The tiles of the map that show a piece of furniture. What stands `y` high is drawn that
        much further up the screen, about two thirds of it."""
        low, high = self.models.bounds(f"interior/{piece['name']}")
        scale, yaw = piece.get("scale", 1), math.radians(piece.get("yaw", 0))
        x, y, z = piece["position"]
        corners = [
            (
                x + scale * (cx * math.cos(yaw) + cz * math.sin(yaw)),
                z + scale * (cz * math.cos(yaw) - cx * math.sin(yaw)),
            )
            for cx in (low[0], high[0])
            for cz in (low[2], high[2])
        ]
        slack = 0.1  # a piece that only just reaches into a tile isn't drawn there
        top = min(c[1] for c in corners) - 0.66 * (y + scale * high[1])
        x0, x1 = min(c[0] for c in corners) + slack, max(c[0] for c in corners) - slack
        y0, y1 = top + slack, max(c[1] for c in corners) - 0.66 * y - slack
        left, up = max(0, math.floor(x0)), max(0, math.floor(y0))
        right, down = min(m["width"], math.ceil(x1)), min(m["height"], math.ceil(y1))
        return Place(index, left, up, max(1, right - left), max(1, down - up))

    # -- models nothing above shows: grass, ledges, bikes, what code places --

    def others(self) -> list[Item]:
        out = []
        for model in self.models.docs:
            if model in self.models.used:
                continue
            several = len(self.models.meshes(model)) > 1 and not model.startswith(("characters", "quaternius"))
            how = {"pieces": True} if several else {}
            out.append(
                Item(model, "other", title(model.rsplit("/", 1)[1]), [self.models.variant("Model", model, **how)])
            )
        return out
