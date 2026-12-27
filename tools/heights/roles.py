"""What a height role says about its tile, for every tool that reads roles.

A role is one or more parts joined by '+' ("face_s+face_e"), each a kind and a direction
(heights.py lists them). Read roles through these functions: a check of the string itself
misses the parts after the first."""

from __future__ import annotations

GROUND, FACE, LIP, CORNER = "ground", "face", "lip", "corner"

# The kinds of each surface. A tile with several is the first that fits: a corner has faces
# or lips on both sides, and a face can end in a lip.
KINDS = ((CORNER, ("corner",)), (FACE, ("face", "side", "door")), (LIP, ("lip",)))


def parts(role: str | None) -> list[tuple[str, str]]:
    """A role's parts as (kind, direction): "corner_out_se" is ("corner_out", "se"), "flat"
    ("flat", ""). None for a tile without a role: no parts."""
    out = []
    for part in (role or "").split("+"):
        kind, sep, direction = part.rpartition("_")
        if part:
            out.append((kind, direction) if sep else (part, ""))
    return out


def surface_class(role: str | None) -> str:
    """What the tile is of a cliff: CORNER, FACE or LIP, else GROUND."""
    kinds = {kind.partition("_")[0] for kind, _ in parts(role)}
    return next((surface for surface, names in KINDS if kinds.intersection(names)), GROUND)


def is_cliff(role: str | None) -> bool:
    return surface_class(role) != GROUND


def directions(role: str | None, kind: str) -> set[str]:
    """The directions of a role's parts of one kind ("ledge_s+ledge_w", "ledge": s and w)."""
    return {d for k, d in parts(role) if k == kind}


def over(role: str | None, wet: bool) -> str | None:
    """A role for what lies north of its tile. The game draws one brown line where ground ends to
    the north, above water and above lower ground alike: "bank_n" is a bank, level with the
    water, or else a lip."""
    return role if role != "bank_n" else "flat" if wet else "lip_n"
