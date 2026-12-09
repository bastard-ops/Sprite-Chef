"""A small humanoid rig for posed character models.

A `Pose` says where the body is: the pelvis (height, sway, yaw/pitch/roll),
how the spine and head bend, and where the hands and feet go. Arms and legs
are solved with two-bone IK, so a walk cycle only needs foot targets and an
archer only needs a bow-hand and a draw-hand target. `Rig.solve()` returns a
frame (rotation R, origin t) for every bone; a character builder then adds
its shapes with `with m.at(t, R):` for each bone.

Character space: metres, +x forward, +y left, +z up, feet on z = 0.
Bone frames: limbs run along their local -z axis (from the joint down to the
next joint), local +x points to the front of the limb (knee caps, shin,
back of the hand), so shapes for a limb are written as if it hung straight
down from the origin with the character looking along +x.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np

from .model import rot


@dataclass
class Body:
    """Bone lengths and joint offsets (defaults: a 1.70 m adult)."""
    hip_height: float = 0.93      # hip joints above the ground in the rest pose
    hip_width: float = 0.090      # half distance between hip joints
    thigh: float = 0.43
    shin: float = 0.42
    ankle: float = 0.075          # ankle joint above the sole
    spine: float = 0.30           # pelvis centre to chest centre
    shoulder_up: float = 0.14     # chest centre to shoulder joint height
    shoulder_width: float = 0.165
    neck: float = 0.16            # chest centre... to the neck base above the shoulders
    head_up: float = 0.12         # neck base to head centre
    upper_arm: float = 0.28
    forearm: float = 0.25


@dataclass
class Pose:
    """Everything is in character space unless noted. Angles in degrees."""
    pelvis: tuple = (0.0, 0.0, 0.0)          # offset from the rest hip centre
    pelvis_rot: tuple = (0.0, 0.0, 0.0)      # yaw, pitch, roll
    spine_rot: tuple = (0.0, 0.0, 0.0)       # chest relative to pelvis
    head_rot: tuple = (0.0, 0.0, 0.0)        # head relative to chest
    hand_l: tuple = (0.02, 0.24, 0.73)       # wrist targets
    hand_r: tuple = (0.02, -0.24, 0.73)
    elbow_l: tuple = (-0.3, 0.6, 0.0)        # pole directions for the elbows
    elbow_r: tuple = (-0.3, -0.6, 0.0)
    hand_l_rot: tuple = (0.0, 0.0, 0.0)      # extra wrist rotation in the forearm frame
    hand_r_rot: tuple = (0.0, 0.0, 0.0)
    foot_l: tuple = (0.0, 0.10, 0.0)         # sole centre under the ankle; z = lift
    foot_r: tuple = (0.0, -0.10, 0.0)
    foot_l_rot: tuple = (0.0, 0.0, 0.0)      # yaw, pitch (toe down = +), roll
    foot_r_rot: tuple = (0.0, 0.0, 0.0)
    knee_l: tuple = (1.0, 0.08, 0.0)         # pole directions for the knees
    knee_r: tuple = (1.0, -0.08, 0.0)
    # whole-body tumble for falls: rotate everything about `fall_pivot`
    fall_pivot: tuple = (0.0, 0.0, 0.0)
    fall_rot: tuple = (0.0, 0.0, 0.0)
    extra: dict = field(default_factory=dict)  # free per-character values (draw, cloth sway, props)

    def with_(self, **kw) -> "Pose":
        return replace(self, **kw)


def _frame(direction, ref):
    """Rotation whose local -z runs along `direction` and local +x leans to `ref`."""
    d = np.asarray(direction, float)
    d = d / np.linalg.norm(d)
    z = -d
    x = np.asarray(ref, float) - np.dot(ref, z) * z
    if np.linalg.norm(x) < 1e-6:
        x = np.cross(z, [0, 1, 0]) if abs(z[1]) < 0.9 else np.cross(z, [1, 0, 0])
    x = x / np.linalg.norm(x)
    y = np.cross(z, x)
    return np.column_stack([x, y, z])


def two_bone(root, target, a, b, pole):
    """Joint position for a two-bone chain root -> joint -> end reaching target."""
    root, target, pole = (np.asarray(v, float) for v in (root, target, pole))
    d = target - root
    dist = float(np.linalg.norm(d))
    dist = min(max(dist, abs(a - b) + 1e-4), (a + b) * 0.9995)
    u = d / max(np.linalg.norm(d), 1e-9)
    v = pole - np.dot(pole, u) * u
    if np.linalg.norm(v) < 1e-6:
        v = np.cross(u, [0, 0, 1])
    v = v / np.linalg.norm(v)
    cos_a = (a * a + dist * dist - b * b) / (2 * a * dist)
    ang = math.acos(max(-1.0, min(1.0, cos_a)))
    joint = root + a * (math.cos(ang) * u + math.sin(ang) * v)
    end = root + u * dist
    return joint, end


class Rig:
    def __init__(self, body: Body | None = None):
        self.b = body or Body()

    def solve(self, p: Pose) -> dict:
        """-> {bone: (R, t)} in character space (before the fall transform)."""
        b = self.b
        bones = {}
        hip_c = np.array([0, 0, b.hip_height]) + np.asarray(p.pelvis, float)
        Rp = rot(*p.pelvis_rot)
        bones["pelvis"] = (Rp, hip_c)
        Rc = Rp @ rot(*p.spine_rot)
        chest = hip_c + Rp @ np.array([0, 0, b.spine * 0.45]) + Rc @ np.array([0, 0, b.spine * 0.55])
        bones["abdomen"] = (Rp @ rot(*(np.asarray(p.spine_rot) * 0.5)), hip_c + Rp @ np.array([0, 0, b.spine * 0.45]))
        bones["chest"] = (Rc, chest)
        neck = chest + Rc @ np.array([0, 0, b.shoulder_up + b.neck * 0.35])
        Rh = Rc @ rot(*p.head_rot)
        bones["neck"] = (Rc @ rot(*(np.asarray(p.head_rot) * 0.4)), neck)
        bones["head"] = (Rh, neck + Rh @ np.array([0.0, 0, b.head_up]))

        fwd_c = Rc[:, 0]
        for side, sgn in (("l", 1), ("r", -1)):
            sh = chest + Rc @ np.array([0, sgn * b.shoulder_width, b.shoulder_up])
            hand = np.asarray(getattr(p, f"hand_{side}"), float)
            pole = Rc @ np.asarray(getattr(p, f"elbow_{side}"), float)
            el, wr = two_bone(sh, hand, b.upper_arm, b.forearm, pole)
            bones[f"upper_arm_{side}"] = (_frame(el - sh, fwd_c), sh)
            # forearm front (+x) = back of the hand; keep it facing outward-forward
            Rf = _frame(wr - el, fwd_c + 0.6 * sgn * Rc[:, 1])
            bones[f"forearm_{side}"] = (Rf, el)
            bones[f"hand_{side}"] = (Rf @ rot(*getattr(p, f"hand_{side}_rot")), wr)
            bones[f"shoulder_{side}"] = (Rc, sh)

            hip = hip_c + Rp @ np.array([0, sgn * b.hip_width, 0])
            foot = np.asarray(getattr(p, f"foot_{side}"), float)
            fyaw, fpitch, froll = getattr(p, f"foot_{side}_rot")
            Rft = rot(fyaw, fpitch, froll)
            ankle = foot + Rft @ np.array([0, 0, b.ankle])
            kpole = np.asarray(getattr(p, f"knee_{side}"), float)
            kn, an = two_bone(hip, ankle, b.thigh, b.shin, kpole)
            bones[f"thigh_{side}"] = (_frame(kn - hip, kpole), hip)
            bones[f"shin_{side}"] = (_frame(an - kn, kpole), kn)
            bones[f"foot_{side}"] = (Rft, an)
        return bones


def lerp_pose(a: Pose, c: Pose, t: float) -> Pose:
    """Blend two poses field by field (angles linearly; fine for small differences)."""
    out = {}
    for f in a.__dataclass_fields__:
        va, vc = getattr(a, f), getattr(c, f)
        if f == "extra":
            keys = set(va) | set(vc)
            out[f] = {k: (va.get(k, vc.get(k)) * (1 - t) + vc.get(k, va.get(k)) * t)
                      if isinstance(va.get(k, vc.get(k)), (int, float)) else (vc if t >= 0.5 else va).get(k, va.get(k))
                      for k in keys}
        else:
            out[f] = tuple(np.asarray(va, float) * (1 - t) + np.asarray(vc, float) * t)
    return Pose(**out)


def ease(t: float) -> float:
    return t * t * (3 - 2 * t)
