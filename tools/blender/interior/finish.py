"""The materials the models share: glass, wood, bare metal, painted metal and stone.

A model only chooses the colour. How each finish looks (the grain in wood, the sheen on metal,
the sky mirrored in glass) is its shader's, godot/assets/lighting/paint_<finish>.gdshader,
which the client picks by the material's name, `set_<finish>` (client/src/world_lighting.cpp).
So a change to a finish there reaches every model, with nothing to export again.

    glass=kit.glass("#6fb6ee")                               a material of its own
    COLOURS = {"post": kit.wood("#d9b76c"), "wall": "#fff"}  cells of a kit.Palette

This module holds what needs no materials; the kit makes those. See overworld/README.md.
"""

import bmesh
from mathutils import Vector

ROUGHNESS = {"glass": 0.2, "wood": 0.8, "metal": 0.3, "painted_metal": 0.4, "stone": 0.9}


class Finish(str):
    """A palette colour that also says what it is made of. It is still its '#rrggbb'."""

    __slots__ = ("finish",)

    def __new__(cls, colour, finish):
        self = super().__new__(cls, colour)
        self.finish = finish
        return self


def wood(colour):
    return Finish(colour, "wood")


def metal(colour):
    """Bare metal: steel, a rail, a hinge."""
    return Finish(colour, "metal")


def painted_metal(colour):
    """Metal under a coat of paint: a lamp post, a railing, a ship's hull."""
    return Finish(colour, "painted_metal")


def stone(colour):
    """Loose rocks (kit.stone, which has two: a rock's top and its sides)."""
    return Finish(colour, "stone")


def material_name(finish):
    return "set_" + finish


def by_finish(colours):
    """{finish: {key: colour}} of the colours that have one."""
    groups = {}
    for key, colour in colours.items():
        if finish := getattr(colour, "finish", None):
            groups.setdefault(finish, {})[key] = str(colour)
    return groups


def lay_grain(me):
    """Point V across the grain, in tiles, for the wood shader to draw it by. The grain runs along
    each loose piece's longest edge, so a mesh of many boards gets each one's own."""
    bm = bmesh.new()
    bm.from_mesh(me)
    uv = bm.loops.layers.uv.active
    seen = set()
    for number, start in enumerate(bm.faces):
        if start in seen:
            continue
        piece, reach = [], [start]
        seen.add(start)
        while reach:
            face = reach.pop()
            piece.append(face)
            for near in (f for e in face.edges for f in e.link_faces if f not in seen):
                seen.add(near)
                reach.append(near)
        _grain_of(piece, uv, number * 0.37 % 5)
    bm.to_mesh(me)
    bm.free()


def _grain_of(piece, uv, start):
    # the first of equally long edges, so that rounding never picks another one
    along, longest = Vector((1, 0, 0)), 0.0
    for edge in (e for f in piece for e in f.edges):
        if (length := edge.calc_length()) > longest * 1.001:
            along, longest = (edge.verts[1].co - edge.verts[0].co) / length, length
    # the broadest side's normal, and the direction across it
    sides = [f for f in piece if abs(f.normal.dot(along)) < 0.5] or piece
    out = max(sides, key=lambda f: round(f.calc_area(), 5)).normal
    out = out - along * out.dot(along)
    out = out.normalized() if out.length > 1e-4 else along.orthogonal().normalized()
    across = along.cross(out)
    for face in piece:
        axis = across if abs(face.normal.dot(out)) >= abs(face.normal.dot(across)) else out
        for loop in face.loops:
            loop[uv].uv.y = start + loop.vert.co.dot(axis)
