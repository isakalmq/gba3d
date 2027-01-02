"""Melts pieces of hair into one, as if they were sculpted from the same clay.

Locks that are only pushed into the hair leave a hard crease where they meet it. Here their union
is sampled on a fine grid, and the creases between them fill up when it is smoothed.
"""

import bpy
from shapes import Part

# In head radii: the grid, and how far the smoothing reaches.
GRID = 0.032
ROUNDS = 10
# The faces that are left. The client draws dozens of people.
FACES = 9000


def fuse(parts):
    """One Part in place of several, all of the same material. It is not subdivided again."""
    objects = []
    for p in parts:
        mesh = bpy.data.meshes.new("lock")
        p.bm.to_mesh(mesh)
        p.bm.free()
        objects.append(bpy.data.objects.new("lock", mesh))
        bpy.context.scene.collection.objects.link(objects[-1])
    with bpy.context.temp_override(
        active_object=objects[0], selected_objects=objects, selected_editable_objects=objects
    ):
        bpy.ops.object.join()
    whole = objects[0]
    for kind, settings in (
        ("SUBSURF", dict(levels=1, render_levels=1)),
        ("REMESH", dict(mode="VOXEL", voxel_size=GRID)),
        ("SMOOTH", dict(factor=0.5, iterations=ROUNDS)),
    ):
        modifier = whole.modifiers.new(kind, kind)
        for key, value in settings.items():
            setattr(modifier, key, value)

    def count():
        return len(whole.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.polygons)

    thin = whole.modifiers.new("DECIMATE", "DECIMATE")
    thin.ratio = 1.0
    thin.ratio = min(1.0, FACES / (2 * count()))
    fused = Part(parts[0].bones, parts[0].material)
    fused.fine = True
    fused.bm.from_mesh(whole.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh())
    whole.to_mesh_clear()
    # Thinning out can leave two faces on the same corners.
    seen = set()
    for f in list(fused.bm.faces):
        corners = frozenset(f.verts)
        if corners in seen:
            fused.bm.faces.remove(f)
        seen.add(corners)
    bpy.data.objects.remove(whole)
    return fused
