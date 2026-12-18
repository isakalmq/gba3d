"""Small-scale ambient occlusion for the Compatibility renderer."""

import math

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def bake_contact(obj, arm, samples=24, radius=0.26):
    """Bake only short contact shadows, so the sun can move freely in-game.

    The artist's T pose leaves gaps at sleeves. Evaluate the skinned mesh in
    Idle and write back by index. The armature modifier preserves vertex order.
    """
    action = bpy.data.actions["Idle"]
    arm.animation_data.action = action
    if hasattr(action, "slots"):
        arm.animation_data.action_slot = action.slots[0]
    bpy.context.scene.frame_set(1)
    posed = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    tree = BVHTree.FromPolygons([v.co for v in posed.vertices], [p.vertices[:] for p in posed.polygons])
    # Deterministic cosine-weighted hemisphere, shared between runs.
    directions = []
    for i in range(samples):
        t = (i + 0.5) / samples
        a = i * math.pi * (3 - math.sqrt(5))
        directions.append(Vector((math.sqrt(t) * math.cos(a), math.sqrt(t) * math.sin(a), math.sqrt(1 - t))))

    occlusion = np.zeros(len(posed.vertices))
    for v in posed.vertices:
        normal = v.normal
        if not normal.length_squared:
            continue
        origin = v.co + normal * 0.002
        frame = normal.to_track_quat("Z", "Y")
        for d in directions:
            distance = tree.ray_cast(origin, frame @ d, radius)[3]
            if distance is not None:
                occlusion[v.index] += (1 - distance / radius) / samples

    arm.animation_data.action = None
    bpy.context.view_layer.update()
    # Diffuse across immediate neighbours to smooth sample noise, keeping
    # boundaries between separate locks of hair, clothing and skin.
    mesh = obj.data
    edges = np.empty(len(mesh.edges) * 2, dtype=np.int32)
    mesh.edges.foreach_get("vertices", edges)
    neighbour = edges.reshape(-1, 2)[:, ::-1].ravel()
    for _ in range(2):
        occlusion = 0.45 * occlusion + 0.55 * np.bincount(edges, occlusion[neighbour]) / np.bincount(edges)
    layer = mesh.color_attributes.new(name="Contact", type="BYTE_COLOR", domain="POINT")
    colours = np.ones((len(mesh.vertices), 4), dtype=np.float32)
    colours[:, :3] -= occlusion[:, None] * [0.76, 0.84, 0.90]
    layer.data.foreach_set("color", colours.ravel())
    mesh.color_attributes.active_color = layer
