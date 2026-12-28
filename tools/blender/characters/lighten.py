"""Make light copies of finished characters, for the web build.

    blender -b --factory-startup --python-exit-code 1 -P tools/blender/characters/lighten.py -- \\
        OUT_DIR MODEL.glb [...] [--keep 0.25]

A generated character has 20,000 to 50,000 triangles, far more than the game's camera shows.
This keeps about 40% of them (a quarter outside the face, --keep) and everything else:
skeleton, weights, animations, materials, vertex colours and names. The parts of the face stay
whole, because the eyes are thin rings inside each other that fall apart when they lose points.
"""

import os
import sys

import bmesh
import bpy

# A part of the model with any of these materials is left alone, all of it.
WHOLE = {"Eyes", "Iris", "Pupil", "Face", "Glasses", "Lenses", "Goggles"}
# How deep a full shadow counts as a dent when choosing which points to keep, in body heights.
DENT = 0.04


def loose_parts(bm):
    """The faces of each connected piece."""
    seen = set()
    for start in bm.faces:
        if start in seen:
            continue
        seen.add(start)
        piece, queue = [], [start]
        while queue:
            face = queue.pop()
            piece.append(face)
            for vert in face.verts:
                for other in vert.link_faces:
                    if other not in seen:
                        seen.add(other)
                        queue.append(other)
        yield piece


def dent(bm, depth):
    """Push the surface in where the soft shadows are, and note by how much on each point.

    The shadows are colours on the points, which the modifier doesn't look at: without this a
    shirt keeps no points in its middle, and the dark of its neck and belt runs all over it.
    """
    shadows = bm.loops.layers.color.active or bm.loops.layers.float_color.active
    moved = bm.verts.layers.float_vector.new("moved")
    bm.normal_update()
    for vert in bm.verts:
        if vert.link_loops and shadows:
            light = min(sum(loop[shadows][:3]) / 3 for loop in vert.link_loops)
            vert[moved] = vert.normal * (light - 1) * depth
    for vert in bm.verts:
        vert.co += vert[moved]


def undent(obj):
    moved = obj.data.attributes["moved"]
    for vert, by in zip(obj.data.vertices, moved.data, strict=True):
        vert.co -= by.vector
    obj.data.attributes.remove(obj.data.attributes["moved"])


def lighten(obj, keep):
    names = [m.name.split(".")[0] for m in obj.data.materials]
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    # The export split the surface at every seam of colour or texture: sew it up again.
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    for face in bm.faces:
        face.select_set(False)
    for piece in loose_parts(bm):
        if WHOLE & {names[f.material_index] for f in piece}:
            for face in piece:
                face.select_set(True)
    whole = sum(f.select for f in bm.faces)
    dent(bm, DENT * obj.dimensions.z)
    # Edges between two colours stay as they are, or a thin stripe would disappear.
    # So do elbows and knees: the arm is straight here, and would keep no rings to bend at.
    weights = bm.verts.layers.deform.verify()
    joints = {g.index for g in obj.vertex_groups if g.name.startswith(("LowerArm", "LowerLeg"))}
    fixed = obj.vertex_groups.new(name="fixed")
    for vert in bm.verts:
        bends = any(0.03 < vert[weights].get(j, 0) < 0.97 for j in joints)
        if bends or len({f.material_index for f in vert.link_faces}) > 1:
            vert[weights][fixed.index] = 1.0
    bm.to_mesh(obj.data)
    bm.free()

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    face_parts = []
    if whole:
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.separate(type="SELECTED")
        bpy.ops.object.mode_set(mode="OBJECT")
        face_parts = [o for o in bpy.context.selected_objects if o is not obj]
    fewer = obj.modifiers.new("fewer", "DECIMATE")
    fewer.ratio = keep
    fewer.vertex_group = fixed.name
    fewer.invert_vertex_group = True
    obj.modifiers.move(len(obj.modifiers) - 1, 0)  # before the armature
    bpy.ops.object.modifier_apply(modifier=fewer.name)
    if face_parts:
        for part in face_parts:
            part.select_set(True)
        obj.select_set(True)
        bpy.ops.object.join()
    obj.vertex_groups.remove(obj.vertex_groups["fixed"])
    undent(obj)
    for polygon in obj.data.polygons:
        polygon.use_smooth = True


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :]
    keep = 0.25
    if "--keep" in argv:
        i = argv.index("--keep")
        keep = float(argv[i + 1])
        del argv[i : i + 2]
    out, *models = argv
    os.makedirs(out, exist_ok=True)
    for model in models:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=model)
        bodies = [o for o in bpy.data.objects if o.type == "MESH" and o.vertex_groups]
        if not bodies:
            raise SystemExit(f"{model}: no skinned mesh")
        before = sum(len(o.data.polygons) for o in bodies)
        for obj in bodies:
            lighten(obj, keep)
        after = sum(len(o.data.polygons) for o in bodies)
        path = os.path.join(out, os.path.basename(model))
        bpy.ops.export_scene.gltf(
            filepath=path,
            export_format="GLB",
            export_animations=True,
            export_animation_mode="ACTIONS",
            export_skins=True,
            export_yup=True,
            export_apply=False,
            export_extras=True,
            export_vertex_color="ACTIVE",
        )
        print(f"LIGHT {os.path.basename(model)}: {before} -> {after} triangles")


main()
