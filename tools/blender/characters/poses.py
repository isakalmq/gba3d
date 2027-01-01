"""Arm poses that a character keeps in every clip, such as hands folded behind the back.

The clips' own arm motion is replaced by one fixed rotation per bone, relative to the
torso, so the arms still breathe and turn with the body.
"""

import math

import bpy
from mathutils import Quaternion, Vector

# Where the left hand's middle goes: (across, back from the spine, height), and where the
# elbow points. The right hand mirrors it. `roll` turns the hand about the forearm. A pose with
# "L" and "R" bends each arm in its own way, and leaves an arm that it doesn't name to the clips.
POSES = {
    # One hand in the other. The elbows stay out to the sides and the hands up: seen from above,
    # forearms that point down and forward make one big V.
    "front": {
        "L": dict(hand=(0.04, -0.62, 1.49), elbow=(1.0, -0.4, -0.2), roll=0.3),
        "R": dict(hand=(0.08, -0.52, 1.44), elbow=(1.0, -0.4, -0.2), roll=0.3),
    },
    "back": dict(hand=(0.09, 0.44, 1.28), elbow=(1.0, 0.55, -0.35), roll=-0.4),
    # Resting on the water, on either side of the chest.
    "swim": dict(hand=(0.47, -0.50, 1.69), elbow=(1.0, 0.45, 0.10), roll=0.2),
    # A microphone in the right hand, in front of the chin.
    "microphone": {"R": dict(hand=(0.13, -0.66, 1.66), elbow=(1.0, 0.25, -0.7), roll=0.9)},
    # A camera on the left shoulder: one hand under it, the other on its lens.
    "camera": {
        "L": dict(hand=(0.44, -0.82, 2.22), elbow=(1.0, 0.1, -0.8), roll=0.6),
        "R": dict(hand=(-0.06, -0.90, 2.30), elbow=(1.0, 0.1, -0.7), roll=0.9),
    },
    # The right hand on a staff that stands beside the body.
    "staff": {"R": dict(hand=(0.62, -0.44, 1.56), elbow=(1.0, 0.3, -0.7), roll=0.9)},
    # Both hands on a swimming ring round the waist.
    "ring": dict(hand=(0.66, -0.26, 1.50), elbow=(0.5, 1.0, -0.2), roll=0.3),
    # A long stick in the right hand, away from the body.
    "carry": {"R": dict(hand=(0.66, -0.46, 1.18), elbow=(1.0, 0.5, -0.4), roll=0.5)},
    "hold": dict(hand=(0.30, -0.58, 1.50), elbow=(0.9, 0.35, -0.7), roll=0.9),
}
# The same for someone who only stands like that: the arms swing again in the other clips. Here
# the hand (`out`) is measured across from the shoulder, so that it fits every build.
STANDS = {
    "hip": {"L": dict(out=(0.19, 0.02, 1.13), elbow=(1.0, 0.35, 0.25), roll=0.4)},
    "hips": dict(out=(0.19, 0.02, 1.13), elbow=(1.0, 0.35, 0.25), roll=0.4),
    "crossed": {
        "L": dict(out=(-0.44, -0.50, 1.44), elbow=(1.0, 0.15, -0.6), roll=0.7),
        "R": dict(out=(-0.36, -0.58, 1.54), elbow=(1.0, 0.15, -0.5), roll=0.7),
    },
    "chin": {"R": dict(out=(-0.24, -0.58, 1.78), elbow=(1.0, 0.0, -1.0), roll=0.9)},
}
# The mitten's middle, along the arm and off the bone's axis (wardrobe.arm_parts).
HAND = Vector((1.20, 0.125, 0.076))
# The rig's shoulder before re-proportioning. A build moves it out and down.
REST_SHOULDER, REST_HEIGHT = 0.32, 1.87


def two_bones(shoulder, target, upper, lower, pole):
    """Where the elbow goes when the arm reaches from the shoulder to the target."""
    reach = target - shoulder
    d = min(reach.length, (upper + lower) * 0.999)
    along = reach.normalized()
    x = (upper * upper - lower * lower + d * d) / (2 * d)
    side = (pole - along * pole.dot(along)).normalized()
    return shoulder + along * x + side * max(0.0, upper * upper - x * x) ** 0.5


def pose_arms(arm, name):
    fold_arms(arm, POSES[name], bpy.data.actions)


def stand(arm, name):
    fold_arms(arm, STANDS[name], [bpy.data.actions["Idle"]])


def fold_arms(arm, both, clips):
    bones = arm.data.bones
    for s, side in ((1, "L"), (-1, "R")):
        pose = both
        if "elbow" not in pose:
            if side not in pose:
                continue
            pose = pose[side]
        upper, lower = bones["UpperArm." + side], bones["LowerArm." + side]
        shoulder, elbow = upper.head_local.copy(), lower.head_local.copy()
        shift = shoulder.x - s * REST_SHOULDER
        drop = shoulder.z - REST_HEIGHT
        hand = Vector((s * HAND.x + shift, shoulder.y + HAND.y, shoulder.z + HAND.z))
        x, y, z = pose.get("hand") or pose["out"]
        if "out" in pose:
            x += abs(shoulder.x)
        goal = Vector((s * x, y, z + drop))
        pole = Vector((s * pose["elbow"][0], *pose["elbow"][1:]))
        axis = (elbow - shoulder).normalized()
        grip = hand - elbow
        roll = Quaternion(axis, s * pose["roll"])
        bent = two_bones(shoulder, goal, (elbow - shoulder).length, grip.length, pole)
        first = axis.rotation_difference(bent - shoulder)
        second = (roll @ grip).rotation_difference(goal - bent) @ roll
        turns = {
            "Shoulder." + side: Quaternion(),
            "UpperArm." + side: first,
            "LowerArm." + side: first.inverted() @ second,
            "Fist." + side: Quaternion(),
        }
        for bone, turn in turns.items():
            if bone in bones:
                hold(bone, turn, bones[bone].matrix_local, clips)


def hold(bone, turn, rest, clips):
    """Key one rotation, given in armature space, over the whole of each clip."""
    rest = rest.to_quaternion()
    local = rest.inverted() @ turn @ rest
    path = f'pose.bones["{bone}"].rotation_quaternion'
    for action in clips:
        start, end = action.frame_range
        for curve in [c for c in action.fcurves if c.data_path == path]:
            action.fcurves.remove(curve)
        for i in range(4):
            curve = action.fcurves.new(path, index=i)
            for frame in (start, end):
                curve.keyframe_points.insert(frame, local[i])


# How a stoop is shared out over the spine. The head comes up again, to look ahead.
STOOP = (("Abdomen", 0.5), ("Torso", 0.5), ("Head", -0.85))


def stoop(arm, degrees):
    """Bend the back forward by this much in every clip, on top of the clips' own motion."""
    for bone, share in STOOP:
        rest = arm.data.bones[bone].matrix_local.to_quaternion()
        turn = Quaternion((1, 0, 0), math.radians(degrees * share))
        local = rest.inverted() @ turn @ rest
        path = f'pose.bones["{bone}"].rotation_quaternion'
        for action in bpy.data.actions:
            curves = sorted((c for c in action.fcurves if c.data_path == path), key=lambda c: c.array_index)
            if len(curves) != 4:
                hold(bone, turn, arm.data.bones[bone].matrix_local, [action])
                continue
            for keys in zip(*(c.keyframe_points for c in curves)):
                turned = local @ Quaternion([k.co.y for k in keys])
                for key, value in zip(keys, turned):
                    key.co.y = value
            for curve in curves:
                curve.update()
