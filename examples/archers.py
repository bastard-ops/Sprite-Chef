"""Example characters: an elven archer and a barbarian archer, 8 directions,
six animations each (idle, walk, attack, aim, hit, die).

    python examples/archers.py                 # bake both into out/archers
    python examples/archers.py elf_archer --quick
    python examples/archers.py --preview       # large stills for checking the models

Both share one humanoid rig (spritebaker.rig) and one set of poses; the
builders only differ in proportions, materials, hair and kit.
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from spritebaker import Camera, Grade, Light, Mat, Model, Quality, Weather, rot  # noqa: E402
from spritebaker.anim import Anim, bake_character  # noqa: E402
from spritebaker.rig import Body, Pose, Rig, ease, lerp_pose  # noqa: E402

# ------------------------------------------------------------------ helpers


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def frame_from(fwd, up):
    """Rotation with columns (x = fwd, y = up x fwd, z = up), orthonormalised."""
    x = unit(fwd)
    z = np.asarray(up, float)
    z = unit(z - np.dot(z, x) * x)
    return np.column_stack([x, np.cross(z, x), z])


def fin(m: Model, pts, mat, thick=0.004):
    """A thin flat convex piece (fletching, flaps): planar points given some thickness."""
    P = np.asarray(pts, float)
    n = unit(np.cross(P[1] - P[0], P[2] - P[0]))
    m.convex(np.vstack([P + n * thick / 2, P - n * thick / 2]), mat)


def tube(m: Model, pts, r0, r1, mat, closed=False):
    """A tapering chain of capsules through `pts`."""
    n = len(pts) - 1
    for i in range(n):
        r = r0 + (r1 - r0) * (i + 0.5) / n
        m.capsule(pts[i], pts[i + 1], r, mat)


# ------------------------------------------------------------------ kits

ELF = {
    "body": Body(),
    "skin": "#f2cfb2",
    "lip": "#c98b84",
    "eye": "#2f4f72",
    "hair": ("#ecd9a0", "#c8ab68"),
    "brow": "#b8995a",
    "metal": "#4d6380",       # steel-blue plate
    "metal_lite": "#a7b6c6",  # trim
    "under": "#2b3446",       # dark padded undercoat
    "cloth": "#ece9e0",       # white skirt
    "leather": "#6e4628",
    "leather_dk": "#3f2816",
    "wood": "#9a6a3a",
    "wood_dk": "#5c3b1f",
    "fletch": "#f2efe6",
    "bow_half": 0.66,         # long bow
}

BARB = {
    "body": Body(shoulder_width=0.17, thigh=0.44, hip_height=0.94),
    "skin": "#d39a6e",
    "lip": "#a8604c",
    "eye": "#3b5a2e",
    "hair": ("#7e3218", "#4f1a0b"),
    "brow": "#5e2410",
    "leather": "#7a4a2a",
    "leather_dk": "#432717",
    "hide": "#d8c8a6",        # pale hide / bone cloth (top, loincloth)
    "fur": "#efe7d6",
    "fur_dk": "#b9a888",
    "wood": "#8b5a30",
    "wood_dk": "#4e2e17",
    "fletch": "#f0ebe0",
    "bow_half": 0.56,         # shorter recurve
}


def mats(k):
    M = {
        "skin": Mat("solid", [k["skin"]], spec=0.10, rough=0.55, wear=0.0),
        "lip": Mat("solid", [k["lip"]], spec=0.2, rough=0.4, wear=0.0),
        "eye": Mat("solid", [k["eye"]], spec=0.6, rough=0.2, wear=0.0),
        "white": Mat("solid", ["#f4f1ea"], spec=0.3, rough=0.3, wear=0.0),
        "hair": Mat("wood_grain", list(k["hair"]), scale=0.04, spec=0.55, rough=0.3, wear=0.0),
        "hair_flat": Mat("solid", [k["hair"][0]], spec=0.5, rough=0.35, wear=0.0),
        "brow": Mat("solid", [k["brow"]], spec=0.1, wear=0.0),
        "leather": Mat("solid", [k["leather"]], spec=0.18, rough=0.6, wear=0.3),
        "leather_dk": Mat("solid", [k["leather_dk"]], spec=0.12, rough=0.7, wear=0.2),
        "wood": Mat("wood_grain", [k["wood"], k["wood_dk"]], scale=0.05, spec=0.3, rough=0.45, wear=0.2),
        "grip": Mat("solid", [k["leather_dk"]], spec=0.1, wear=0.0),
        "string": Mat("solid", ["#e9e2cc"], spec=0.1, wear=0.0),
        "fletch": Mat("solid", [k["fletch"]], spec=0.05, wear=0.0),
        "fletch_red": Mat("solid", ["#a8322a"], spec=0.05, wear=0.0),
        "shaft": Mat("solid", ["#c9a777"], spec=0.1, wear=0.0),
        "steel": Mat("solid", ["#b9bec4"], spec=1.4, rough=0.2, wear=0.0),
    }
    if "metal" in k:
        M["metal"] = Mat("solid", [k["metal"]], spec=1.3, rough=0.22, wear=0.5)
        M["metal_lite"] = Mat("solid", [k["metal_lite"]], spec=1.5, rough=0.2, wear=0.3)
        M["under"] = Mat("canvas", [k["under"]], scale=0.3, spec=0.08, rough=0.8, wear=0.0)
        M["cloth"] = Mat("canvas", [k["cloth"]], scale=0.25, spec=0.08, rough=0.8, wear=0.0)
    if "fur" in k:
        M["hide"] = Mat("canvas", [k["hide"]], scale=0.25, spec=0.08, rough=0.8, wear=0.0)
        M["fur"] = Mat("noise", [k["fur"], k["fur_dk"]], scale=0.03, spec=0.05, rough=0.9, wear=0.0)
    return M


# ------------------------------------------------------------------ body


def body(m: Model, B: dict, M: dict, k: dict, female_build=1.0):
    """Skin-level body shared by both archers."""
    sk = M["skin"]
    # pelvis + abdomen + ribcage
    with m.at(*B["pelvis"][::-1]):
        m.ellipsoid((0.105, 0.150, 0.105), sk, pos=(-0.005, 0, 0.0))
        m.ellipsoid((0.085, 0.07, 0.09), sk, pos=(-0.04, 0.055, -0.03))   # glutes
        m.ellipsoid((0.085, 0.07, 0.09), sk, pos=(-0.04, -0.055, -0.03))
    with m.at(*B["abdomen"][::-1]):
        m.ellipsoid((0.085, 0.118, 0.12), sk, pos=(0.0, 0, 0.04))
    with m.at(*B["chest"][::-1]):
        m.ellipsoid((0.095, 0.135, 0.14), sk, pos=(0.0, 0, 0.03))
        m.ellipsoid((0.085, 0.16, 0.06), sk, pos=(-0.01, 0, 0.12))          # shoulder girdle
        for s in (1, -1):
            m.sphere(0.052, sk, pos=(0.055, s * 0.058, 0.035))                # bust (covered by kit)
    with m.at(*B["neck"][::-1]):
        m.capsule((0, 0, -0.08), (0.005, 0, 0.07), 0.042, sk)
    # limbs
    for s in "lr":
        with m.at(*B[f"shoulder_{s}"][::-1]):
            m.ellipsoid((0.05, 0.048, 0.045), sk, pos=(0, 0, -0.01))
        with m.at(*B[f"upper_arm_{s}"][::-1]):
            m.capsule((0, 0, -0.01), (0, 0, -0.26), 0.040, sk)
            m.ellipsoid((0.045, 0.042, 0.10), sk, pos=(0.0, 0, -0.10))
        with m.at(*B[f"forearm_{s}"][::-1]):
            m.capsule((0, 0, 0), (0, 0, -0.23), 0.032, sk)
            m.ellipsoid((0.040, 0.038, 0.08), sk, pos=(0, 0, -0.06))
        with m.at(*B[f"hand_{s}"][::-1]):
            m.ellipsoid((0.030, 0.042, 0.050), sk, pos=(0.0, 0, -0.045))
            m.capsule((0.0, 0, -0.03), (0.015, 0, -0.075), 0.017, sk)         # thumb side
        with m.at(*B[f"thigh_{s}"][::-1]):
            m.capsule((0, 0, 0), (0, 0, -0.41), 0.062, sk)
            m.ellipsoid((0.078, 0.076, 0.17), sk, pos=(0.005, 0, -0.15))
        with m.at(*B[f"shin_{s}"][::-1]):
            m.sphere(0.046, sk)
            m.capsule((0, 0, 0), (0, 0, -0.37), 0.040, sk)
            m.ellipsoid((0.052, 0.052, 0.12), sk, pos=(-0.012, 0, -0.11))


def face(m: Model, B: dict, M: dict, k: dict, ears: str):
    """Head and face in the head frame (origin at the head centre, +x = looking direction)."""
    with m.at(*B["head"][::-1]):
        m.ellipsoid((0.098, 0.080, 0.110), M["skin"], pos=(0, 0, 0.005))
        m.ellipsoid((0.065, 0.060, 0.055), M["skin"], pos=(0.035, 0, -0.055))   # jaw / chin
        m.ellipsoid((0.022, 0.012, 0.024), M["skin"], pos=(0.098, 0, -0.012))   # nose
        m.ellipsoid((0.012, 0.022, 0.007), M["lip"], pos=(0.088, 0, -0.058))    # mouth
        for s in (1, -1):
            m.ellipsoid((0.008, 0.016, 0.011), M["white"], pos=(0.083, s * 0.034, 0.008))
            m.sphere(0.0085, M["eye"], pos=(0.088, s * 0.034, 0.008))
            m.ellipsoid((0.010, 0.022, 0.005), M["brow"], pos=(0.088, s * 0.036, 0.030),
                        rotation=rot(roll=-s * 8))
            if ears == "elf":   # long, swept-back pointed ears
                m.convex([(0.010, s * 0.070, 0.020), (-0.020, s * 0.072, 0.030), (0.000, s * 0.075, -0.030),
                          (-0.020, s * 0.074, -0.020), (-0.075, s * 0.135, 0.090), (-0.068, s * 0.128, 0.094)],
                         M["skin"])
            else:
                m.ellipsoid((0.018, 0.010, 0.030), M["skin"], pos=(-0.005, s * 0.078, -0.005))


# ------------------------------------------------------------------ hair


def elf_hair(m: Model, B: dict, M: dict, p: Pose):
    sway = p.extra.get("hair_sway", 0.0)
    H = M["hair"]
    with m.at(*B["head"][::-1]):
        m.ellipsoid((0.104, 0.090, 0.104), H, pos=(-0.018, 0, 0.032))          # crown
        m.ellipsoid((0.060, 0.088, 0.04), H, pos=(0.045, 0, 0.085), rotation=rot(pitch=20))  # front
        for s in (1, -1):   # locks framing the face, over the ears' roots
            m.ellipsoid((0.035, 0.030, 0.10), H, pos=(0.035, s * 0.080, -0.04), rotation=rot(roll=s * 6))
    # long hair: hangs from the back of the head, follows the chest, swings with `sway`
    Rh, th = B["head"]
    Rc, tc = B["chest"]
    root = th + Rh @ np.array([-0.07, 0, 0.02])
    for s, off in ((0, 0.0), (1, 0.06), (-1, -0.06)):
        pts = [root + Rh @ np.array([0, off * 0.8, 0])]
        for i, (back, down) in enumerate(((-0.11, -0.12), (-0.125, -0.30), (-0.12, -0.46))):
            pts.append(tc + Rc @ np.array([back - 0.01 * abs(s), off * (1.25 + 0.2 * i) + sway * 0.04 * (i + 1),
                                           0.20 + down]))
        tube(m, pts, 0.055 if s == 0 else 0.042, 0.030, H)
    for s in (1, -1):  # front strands over the shoulders down to the chest
        a = th + Rh @ np.array([0.0, s * 0.085, -0.06])
        b = tc + Rc @ np.array([0.05, s * 0.120, 0.08])
        c = tc + Rc @ np.array([0.07, s * 0.105, -0.04])
        tube(m, [a, b, c], 0.03, 0.02, H)


def barb_hair(m: Model, B: dict, M: dict, p: Pose):
    sway = p.extra.get("hair_sway", 0.0)
    H = M["hair"]
    with m.at(*B["head"][::-1]):
        m.ellipsoid((0.104, 0.088, 0.102), H, pos=(-0.020, 0, 0.034))
        m.ellipsoid((0.055, 0.085, 0.035), H, pos=(0.050, 0, 0.085), rotation=rot(pitch=25))
        for s in (1, -1):  # loose strands at the temples
            m.ellipsoid((0.025, 0.022, 0.07), H, pos=(0.055, s * 0.075, -0.010), rotation=rot(roll=s * 10))
        m.prism(0.022, 0.03, M["leather_dk"], sides=10, axis="x", pos=(-0.105, 0, 0.085))  # tie
    # high ponytail: springs up and back, then falls to the shoulder blades
    Rh, th = B["head"]
    a = th + Rh @ np.array([-0.105, 0, 0.07])
    b = a + Rh @ np.array([-0.06, 0, 0.015])
    c = b + np.array([0, 0, -0.10]) + Rh @ np.array([-0.035, sway * 0.04, 0])
    d = c + np.array([0, 0, -0.14]) + Rh @ np.array([-0.005, sway * 0.07, 0])
    e = d + np.array([0, 0, -0.13]) + Rh @ np.array([0.015, sway * 0.10, 0])
    tube(m, [a, b, c, d, e], 0.040, 0.016, H)
    m.ellipsoid((0.045, 0.045, 0.065), H, pos=tuple(b * 0.6 + c * 0.4))


# ------------------------------------------------------------------ outfits


def elf_outfit(m: Model, B: dict, M: dict, p: Pose):
    met, lite, und, cl = M["metal"], M["metal_lite"], M["under"], M["cloth"]
    with m.at(*B["chest"][::-1]):
        m.ellipsoid((0.112, 0.150, 0.160), und, pos=(-0.004, 0, 0.03))           # padded jack
        m.ellipsoid((0.118, 0.150, 0.150), met, pos=(0.010, 0, 0.035))           # cuirass
        for s in (1, -1):
            m.sphere(0.060, met, pos=(0.062, s * 0.060, 0.040))
        m.prism(0.052, 0.012, lite, sides=14, axis="z", pos=(0.0, 0, 0.165))   # gorget rim
        m.ellipsoid((0.060, 0.090, 0.028), met, pos=(0.02, 0, 0.15))
    with m.at(*B["abdomen"][::-1]):
        m.ellipsoid((0.098, 0.130, 0.10), met, pos=(0.004, 0, 0.03))            # lames
        m.frustum(0.120, 0.128, 0.035, lite, sides=18, pos=(0.0, 0, -0.05))
    with m.at(*B["pelvis"][::-1]):
        m.frustum(0.135, 0.142, 0.05, M["leather"], sides=18, pos=(0.0, 0, 0.06))  # belt
        m.box((0.02, 0.05, 0.04), M["steel"], pos=(0.14, 0, 0.06))
    # white skirt: hull of the waist ring and a hem between the knees
    Rp, tp = B["pelvis"]
    ring = [tp + Rp @ np.array([0.125 * math.cos(a), 0.140 * math.sin(a), 0.045]) for a in np.linspace(0, math.tau, 14, endpoint=False)]
    kl, kr = (B[f"shin_{s}"][1] for s in "lr")
    tl, tr = (B[f"thigh_{s}"][1] for s in "lr")
    hl, hr = tl + (kl - tl) * 0.80, tr + (kr - tr) * 0.80
    c = (hl + hr) / 2
    half = max(np.linalg.norm(hl - hr) / 2 + 0.08, 0.19)
    axis = unit(np.r_[(hl - hr)[:2], 0.0]) if np.linalg.norm((hl - hr)[:2]) > 1e-3 else np.array([0, 1.0, 0])
    side = np.array([-axis[1], axis[0], 0.0])
    hem = [c + axis * half * math.cos(a) + side * 0.17 * math.sin(a) + np.array([0, 0, 0.02 * math.sin(3 * a)])
           for a in np.linspace(0, math.tau, 14, endpoint=False)]
    m.convex(np.array(ring + hem), cl)
    # tassets over the hips
    for s in "lr":
        sg = 1 if s == "l" else -1
        with m.at(*B[f"shoulder_{s}"][::-1]):
            m.ellipsoid((0.078, 0.070, 0.058), met, pos=(0.0, sg * 0.018, 0.012))   # pauldron
            m.ellipsoid((0.070, 0.064, 0.040), lite, pos=(0.0, sg * 0.022, -0.030))
        with m.at(*B[f"upper_arm_{s}"][::-1]):
            m.capsule((0, 0, -0.04), (0, 0, -0.25), 0.046, und)
        with m.at(*B[f"forearm_{s}"][::-1]):
            m.capsule((0, 0, -0.02), (0, 0, -0.21), 0.040, met)                    # vambrace
            m.frustum(0.046, 0.044, 0.025, lite, sides=14, pos=(0, 0, -0.20))
            m.sphere(0.042, met)                                                     # couter
        with m.at(*B[f"hand_{s}"][::-1]):
            m.ellipsoid((0.034, 0.046, 0.054), M["leather_dk"], pos=(0.0, 0, -0.045))
        with m.at(*B[f"thigh_{s}"][::-1]):
            m.capsule((0, 0, -0.18), (0, 0, -0.40), 0.066, und)                     # hose under the skirt
        with m.at(*B[f"shin_{s}"][::-1]):
            m.sphere(0.058, met, pos=(0.012, 0, 0.0))                                 # poleyn
            m.ellipsoid((0.032, 0.060, 0.035), lite, pos=(0.045, 0, 0.0))
            m.capsule((0, 0, -0.03), (0, 0, -0.35), 0.050, met)                       # greave
            m.ellipsoid((0.058, 0.058, 0.12), met, pos=(-0.008, 0, -0.12))
        with m.at(*B[f"foot_{s}"][::-1]):
            m.ellipsoid((0.125, 0.050, 0.052), met, pos=(0.045, 0, -0.030))           # sabaton
            m.box((0.24, 0.085, 0.02), M["leather_dk"], pos=(0.04, 0, -0.068))
            m.capsule((0.0, 0, 0.0), (-0.02, 0, -0.035), 0.05, met)


def barb_outfit(m: Model, B: dict, M: dict, p: Pose):
    hide, fur, lea, dk = M["hide"], M["fur"], M["leather"], M["leather_dk"]
    with m.at(*B["chest"][::-1]):
        for s in (1, -1):    # hide top
            m.sphere(0.059, hide, pos=(0.058, s * 0.058, 0.035))
        m.ellipsoid((0.100, 0.140, 0.055), hide, pos=(0.0, 0, 0.015))
        for s in (1, -1):
            m.capsule((0.06, s * 0.07, 0.08), (0.0, s * 0.09, 0.17), 0.010, dk)     # straps
    with m.at(*B["pelvis"][::-1]):
        m.frustum(0.120, 0.128, 0.055, lea, sides=18, pos=(0.0, 0, 0.05))        # belt
        m.frustum(0.130, 0.134, 0.018, fur, sides=18, pos=(0.0, 0, 0.085))
        m.ellipsoid((0.11, 0.150, 0.085), hide, pos=(-0.005, 0, -0.005))         # briefs
        m.prism(0.02, 0.02, M["steel"], sides=10, axis="x", pos=(0.13, 0, 0.05))
    # loincloth flaps (front and back) hang between the thighs
    Rp, tp = B["pelvis"]
    kl, kr = (B[f"shin_{s}"][1] for s in "lr")
    mid = (kl + kr) / 2
    for fb, mat in ((1, hide), (-1, lea)):
        top = tp + Rp @ np.array([fb * 0.125, 0, 0.02])
        bot = np.array([top[0] * 0.5 + mid[0] * 0.5 + fb * 0.07, top[1] * 0.5 + mid[1] * 0.5, top[2] - 0.36])
        a = unit(Rp @ np.array([0, 1.0, 0]))
        pts = [top + a * 0.075, top - a * 0.075, bot + a * 0.055, bot - a * 0.055]
        n = unit(np.cross(pts[1] - pts[0], pts[2] - pts[0]))
        m.convex(np.array(pts + [q - n * 0.012 for q in pts]), mat)
    for s in "lr":
        with m.at(*B[f"shoulder_{s}"][::-1]):
            pass
        with m.at(*B[f"forearm_{s}"][::-1]):
            m.capsule((0, 0, -0.06), (0, 0, -0.21), 0.038, lea)                      # bracer
            m.frustum(0.040, 0.040, 0.012, dk, sides=12, pos=(0, 0, -0.10))
            m.frustum(0.040, 0.040, 0.012, dk, sides=12, pos=(0, 0, -0.17))
        with m.at(*B[f"upper_arm_{s}"][::-1]):
            m.frustum(0.045, 0.045, 0.015, dk, sides=12, pos=(0, 0, -0.08))         # arm band
        with m.at(*B[f"hand_{s}"][::-1]):
            m.ellipsoid((0.032, 0.044, 0.052), dk, pos=(0.0, 0, -0.045))
        with m.at(*B[f"shin_{s}"][::-1]):
            m.ellipsoid((0.078, 0.080, 0.075), fur, pos=(0.004, 0, -0.20))           # fur cuff
            m.capsule((0, 0, -0.22), (0, 0, -0.36), 0.054, lea)                        # boot shaft
            m.frustum(0.058, 0.058, 0.012, dk, sides=12, pos=(0, 0, -0.29))
        with m.at(*B[f"foot_{s}"][::-1]):
            m.ellipsoid((0.118, 0.054, 0.054), lea, pos=(0.04, 0, -0.03))
            m.box((0.23, 0.085, 0.02), dk, pos=(0.035, 0, -0.068))


# ------------------------------------------------------------------ gear


def bow(m: Model, M: dict, k: dict, grip, fwd, up, draw=0.0, arrow=True, recurve=False):
    """Bow whose grip sits at `grip`; its back faces `fwd`. `draw` = metres the
    string is pulled back from the brace height."""
    R = frame_from(fwd, up)
    L = k["bow_half"]
    bend = 0.085 + 0.22 * draw * (0.6 if recurve else 1.0)
    pts = []
    for i in range(-8, 9):
        t = i / 8
        x = -bend * t * t
        if recurve and abs(t) > 0.78:   # tips flick forward
            x += 0.20 * (abs(t) - 0.78) ** 1.0
        pts.append(np.asarray(grip) + R @ np.array([x + 0.02, 0, L * t]))
    for i in range(16):
        tt = abs((i + 0.5) / 8 - 1)
        r = 0.018 - 0.010 * tt
        m.capsule(pts[i], pts[i + 1], r, M["grip"] if tt < 0.14 else M["wood"])
    top, bot = pts[-1], pts[0]
    brace = -bend - 0.12 + 0.02
    nock = np.asarray(grip) + R @ np.array([brace - draw, 0, 0.0])
    m.capsule(top, nock, 0.0045, M["string"])
    m.capsule(nock, bot, 0.0045, M["string"])
    if arrow:
        arrow_at(m, M, nock, R[:, 0], length=0.78)
    return nock


def arrow_at(m: Model, M: dict, nock, direction, length=0.78, red=False):
    d = unit(direction)
    tip = nock + d * length
    m.capsule(nock, tip - d * 0.04, 0.0055, M["shaft"])
    m.frustum(0.014, 0.001, 0.05, M["steel"], sides=6, axis="z",
              pos=tuple(tip - d * 0.02), rotation=frame_from(np.cross(d, [0, 0, 1]) if abs(d[2]) < 0.9 else [1, 0, 0], d))
    side = unit(np.cross(d, [0, 0, 1]) if abs(d[2]) < 0.9 else np.cross(d, [1, 0, 0]))
    up = np.cross(side, d)
    for i, v in enumerate((up, side, -side)):
        a = nock + d * 0.02
        b = nock + d * 0.12
        fin(m, [a, b, a + v * 0.022, b + v * 0.008, a + v * 0.022 + d * 0.01], M["fletch_red" if (red and i == 0) else "fletch"])


def quiver(m: Model, B: dict, M: dict, k: dict, style: str):
    """On the back, mouth over the right shoulder."""
    Rc, tc = B["chest"]
    base = tc + Rc @ np.array([-0.16, 0.06, -0.22])
    top = tc + Rc @ np.array([-0.15, -0.09, 0.20])
    ax = unit(top - base)
    Rq = frame_from(np.cross(ax, Rc[:, 1]) if abs(np.dot(ax, Rc[:, 1])) < 0.95 else Rc[:, 0], ax)
    length = float(np.linalg.norm(top - base))
    mid = (base + top) / 2
    mat = M["leather"]
    m.frustum(0.042, 0.052, length, mat, sides=12, axis="z", pos=tuple(mid), rotation=Rq)
    m.frustum(0.054, 0.054, 0.02, M["leather_dk"], sides=12, axis="z", pos=tuple(top - ax * 0.02), rotation=Rq)
    m.frustum(0.045, 0.045, 0.02, M["leather_dk"], sides=12, axis="z", pos=tuple(base + ax * 0.05), rotation=Rq)
    if style == "elf":
        m.frustum(0.054, 0.054, 0.015, M["metal_lite"], sides=12, axis="z", pos=tuple(mid), rotation=Rq)
    else:
        m.ellipsoid((0.05, 0.05, 0.03), M["fur"], pos=tuple(top - ax * 0.01), rotation=Rq)
    for i, (dx, dy) in enumerate(((0.015, 0.01), (-0.012, 0.018), (0.0, -0.02), (-0.02, -0.005))):
        a = top + Rq @ np.array([dx, dy, 0.0])
        d = unit(ax + Rq @ np.array([dx, dy, 0]) * 2)
        m.capsule(a - d * 0.05, a + d * 0.05, 0.005, M["shaft"])
        f = a + d * 0.02
        for v in (Rq[:, 0], Rq[:, 1]):
            fin(m, [f, f + d * 0.10, f + v * 0.018, f + d * 0.08 + v * 0.008], M["fletch_red" if (style != "elf" and i % 2) else "fletch"])
    # strap across the chest from the left shoulder to the right hip
    s1 = tc + Rc @ np.array([0.03, 0.12, 0.15])
    s2 = tc + Rc @ np.array([0.115, 0.02, 0.03])
    s3 = tc + Rc @ np.array([0.09, -0.11, -0.13])
    tube(m, [top - ax * 0.05, tc + Rc @ np.array([-0.06, 0.13, 0.17]), s1, s2, s3, base + ax * 0.05], 0.012, 0.012,
         M["leather_dk"])


# ------------------------------------------------------------------ builder


def build_archer(kind: str):
    k = ELF if kind == "elf" else BARB
    M = mats(k)
    rig = Rig(k["body"])

    def build(p: Pose) -> Model:
        m = Model(f"{kind}_archer")
        B = rig.solve(p)
        body(m, B, M, k)
        face(m, B, M, k, ears="elf" if kind == "elf" else "human")
        if kind == "elf":
            elf_hair(m, B, M, p)
            elf_outfit(m, B, M, p)
        else:
            barb_hair(m, B, M, p)
            barb_outfit(m, B, M, p)
        quiver(m, B, M, k, kind)
        e = p.extra
        if not e.get("bow_dropped"):
            Rh, th = B["hand_l"]
            grip = th + Rh @ np.array([0.0, 0, -0.05])
            fwd = e.get("bow_fwd")
            up = e.get("bow_up")
            if fwd is None:   # bow at rest in the hand: perpendicular to the fist
                fwd, up = Rh[:, 0], -Rh[:, 1]
            bow(m, M, k, grip, fwd, up, draw=e.get("draw", 0.0), arrow=e.get("nocked", False),
                recurve=kind != "elf")
        if any(abs(a) > 1e-6 for a in p.fall_rot):
            piv = np.asarray(p.fall_pivot, float)
            Rf = rot(*p.fall_rot)
            m.shapes = [s.transformed(np.eye(3), -piv).transformed(Rf, piv) for s in m.shapes]
            lo = min(s.bounds()[0][2] for s in m.shapes)
            m.shapes = [s.transformed(np.eye(3), np.array([0, 0, -lo])) for s in m.shapes]
        if e.get("bow_dropped"):   # lies flat on the ground, added after the fall
            g = np.asarray(e.get("bow_ground", (0.35, 0.45, 0.02)))
            bow(m, M, k, g, fwd=(0, 0.15, 1), up=(1, 0.35, 0), draw=0.0, arrow=False, recurve=kind != "elf")
        return m

    return build


# ------------------------------------------------------------------ poses

STAND = Pose(
    pelvis=(0.0, 0.0, -0.012),
    foot_l=(0.02, 0.115, 0.0), foot_r=(-0.02, -0.115, 0.0),
    foot_l_rot=(10, 0, 0), foot_r_rot=(-10, 0, 0),
    hand_l=(0.10, 0.245, 0.80), hand_r=(0.0, -0.25, 0.77),
    elbow_l=(-0.4, 0.6, 0), elbow_r=(-0.4, -0.6, 0),
    hand_l_rot=(0, 0, 0),
    extra={"bow_fwd": (1.0, 0.25, -0.1), "bow_up": (0.25, 0.0, 1.0), "hair_sway": 0.0},
)

# full draw: left side to the target (+x), arrow at the right cheek
AIM_Z = 1.45
AIM = Pose(
    pelvis=(-0.02, 0.0, -0.03), pelvis_rot=(-45, 0, 0), spine_rot=(-38, 2, 0), head_rot=(78, 6, 0),
    foot_l=(0.17, 0.10, 0.0), foot_r=(-0.17, -0.09, 0.0),
    foot_l_rot=(-25, 0, 0), foot_r_rot=(-70, 0, 0),
    knee_l=(1, 0.3, 0), knee_r=(0.6, -0.8, 0),
    hand_l=(0.56, -0.05, AIM_Z), hand_r=(0.06, -0.07, AIM_Z - 0.01),
    elbow_l=(0, 1, -0.6), elbow_r=(-0.15, -1.0, 0.15),
    extra={"bow_fwd": (1.0, 0, 0), "bow_up": (0.0, 0.12, 1.0), "draw": 0.48, "nocked": True, "hair_sway": 0.0},
)


def aim_with(draw: float, nocked=True, follow=0.0) -> Pose:
    """AIM with the right hand wherever the string is at `draw` metres."""
    bend = 0.085 + 0.22 * draw
    grip_x = AIM.hand_l[0] + 0.05
    nock_x = grip_x - bend - 0.10 - draw
    p = AIM.with_(hand_r=(nock_x - 0.035 - follow, -0.07 - follow * 0.4, AIM_Z - 0.01 + follow * 0.15),
                  extra={**AIM.extra, "draw": draw, "nocked": nocked})
    return p


def idle_anim(n=8):
    out = []
    for i in range(n):
        ph = math.tau * i / n
        b = math.sin(ph)
        out.append(STAND.with_(
            pelvis=(0.0, 0.004 * math.sin(ph + 1), -0.012 + 0.004 * b),
            spine_rot=(0, 1.5 * b, 0), head_rot=(4 * math.sin(ph * 0.5 + 0.3), -1.5 * b, 0),
            hand_l=(0.10, 0.245, 0.80 + 0.006 * b), hand_r=(0.0 + 0.008 * b, -0.25, 0.77 + 0.006 * b),
            extra={**STAND.extra, "hair_sway": 0.3 * math.sin(ph)}))
    return out


def walk_anim(n=8, stride=0.21):
    out = []
    for i in range(n):
        ph = math.tau * i / n
        feet = {}
        for s, off, y in (("l", 0.0, 0.11), ("r", math.pi, -0.11)):
            a = ph + off
            x = stride * math.cos(a)
            lift = max(0.0, -math.sin(a))
            z = 0.10 * lift ** 1.2
            pitch = 0.0
            if lift > 0 and math.cos(a) < 0.3:
                pitch = 35 * lift * (1 - max(0, math.cos(a)))     # toe-off
            if lift == 0 and math.cos(a) > 0.6:
                pitch = -12 * (math.cos(a) - 0.6) / 0.4          # heel strike
            feet[s] = ((x, y, z), (0, pitch, 0))
        bob = -0.045 - 0.022 * (1 + math.cos(2 * ph)) / 2
        sw = math.cos(ph)
        out.append(STAND.with_(
            pelvis=(0.03, 0.012 * math.sin(ph), bob), pelvis_rot=(8 * sw, 4, 0), spine_rot=(-14 * sw, 2, 0),
            head_rot=(6 * sw, 0, 0),
            foot_l=feet["l"][0], foot_l_rot=feet["l"][1], foot_r=feet["r"][0], foot_r_rot=feet["r"][1],
            hand_r=(0.03 + 0.16 * sw, -0.25, 0.80 + 0.03 * abs(sw)),
            hand_l=(0.10 - 0.08 * sw, 0.25, 0.82),
            extra={**STAND.extra, "hair_sway": 0.8 * math.sin(ph)}))
    return out


READY = AIM.with_(  # bow raised, arrow nocked, string not yet drawn
    pelvis_rot=(-40, 0, 0), spine_rot=(-30, 0, 0), head_rot=(68, 4, 0),
    hand_l=(0.52, -0.02, 1.30), hand_r=(0.20, -0.10, 1.22),
    extra={**AIM.extra, "bow_up": (0.25, 0.1, 1.0), "draw": 0.0, "nocked": True})


def attack_anim(release=5, frames=8):
    """Raise, draw, loose on frame `release`, recover. Games that land every attack at a fixed
    fraction of the animation can move the release to match (Battleoath: 0.45 of 8 -> frame 3)."""
    poses = [READY]
    for i in range(1, release):
        d = 0.48 * min(1.0, i / max(1, release - 1) * 1.08)
        t = ease(i / max(1, release - 1))
        p = lerp_pose(READY, aim_with(d), min(1.0, t * 1.15))
        p.extra.update(draw=d, nocked=True, bow_up=AIM.extra["bow_up"] if t > 0.3 else READY.extra["bow_up"])
        if t > 0.3:
            p = p.with_(hand_r=aim_with(d).hand_r)
        poses.append(p)
    rel = aim_with(0.0, nocked=False, follow=0.10)
    rel = rel.with_(hand_l=(0.58, -0.05, AIM_Z + 0.02))
    poses.append(rel)                                                  # release: string snaps, hand flies back
    after = frames - release - 1
    for k in range(after):
        t = 0.45 + 0.5 * k / max(1, after - 1) if after > 1 else 0.6
        poses.append(lerp_pose(rel, READY, t).with_(extra={**READY.extra, "nocked": False}))
    return poses


def aim_hold_anim(n=4):
    out = []
    for i in range(n):
        b = math.sin(math.tau * i / n)
        p = aim_with(0.48 + 0.006 * b)
        p = p.with_(spine_rot=(AIM.spine_rot[0], AIM.spine_rot[1] + 0.8 * b, 0),
                    pelvis=(AIM.pelvis[0], AIM.pelvis[1], AIM.pelvis[2] + 0.003 * b))
        out.append(p)
    return out


def hit_anim():
    hit = STAND.with_(pelvis=(-0.05, 0, -0.04), pelvis_rot=(0, -8, 0), spine_rot=(10, -16, 0), head_rot=(-10, -18, 6),
                      hand_l=(0.05, 0.32, 0.92), hand_r=(-0.02, -0.33, 0.94),
                      foot_l=(0.08, 0.12, 0.0), extra={**STAND.extra, "hair_sway": 1.0})
    return [lerp_pose(STAND, hit, 0.7), hit, lerp_pose(hit, STAND, 0.5), lerp_pose(hit, STAND, 0.85)]


def die_anim():
    """Struck, knees give, topples backwards and lies on her back; the bow falls beside her."""
    hit = hit_anim()[1]
    sag = STAND.with_(pelvis=(-0.06, 0, -0.16), pelvis_rot=(0, -4, 0), spine_rot=(0, 14, 0), head_rot=(0, 22, 0),
                      foot_l=(0.12, 0.13, 0.0), foot_r=(-0.02, -0.13, 0.0),
                      hand_l=(0.16, 0.30, 0.66), hand_r=(0.12, -0.28, 0.66), extra={**STAND.extra, "hair_sway": -0.4})
    flat = STAND.with_(pelvis=(-0.04, 0, -0.06), pelvis_rot=(0, 0, 0), spine_rot=(0, -6, 0), head_rot=(25, -10, 0),
                       foot_l=(0.05, 0.20, 0.0), foot_r=(-0.02, -0.18, 0.0), foot_l_rot=(25, -10, 0), foot_r_rot=(-25, -10, 0),
                       hand_l=(0.05, 0.55, 1.15), hand_r=(0.10, -0.52, 1.0), elbow_l=(0, 1, 0.3), elbow_r=(0, -1, 0.3),
                       extra={**STAND.extra, "hair_sway": 0.0})
    poses = [hit, lerp_pose(hit, sag, 0.6), sag]
    for t, pitch in zip((0.15, 0.4, 0.7, 0.92, 1.0), (-18, -42, -66, -84, -89)):
        p = lerp_pose(sag, flat, t).with_(fall_pivot=(-0.10, 0, 0), fall_rot=(0, pitch, 0))
        p.extra.update(bow_dropped=t > 0.3, bow_ground=(-0.35, 0.62, 0.03))
        poses.append(p)
    return poses


ANIMS = {
    "idle": lambda: Anim(idle_anim(), fps=6, loop=True),
    "walk": lambda: Anim(walk_anim(), fps=12, loop=True),
    "attack": lambda release=5: Anim(attack_anim(release), fps=10, loop=False, events={"release": release}),
    "aim": lambda: Anim(aim_hold_anim(), fps=6, loop=True),
    "hit": lambda: Anim(hit_anim(), fps=10, loop=False),
    "die": lambda: Anim(die_anim(), fps=9, loop=False),
}

UNITS = {"elf_archer": "elf", "barbarian_archer": "barb"}

CAM = Camera(ppm=44, elevation=38, margin_px=2)
LIGHT = Light(sun_azimuth=135, sun_elevation=62, shadow_opacity=0.45, sun_softness=0.12)
GRADE = Grade(saturation=1.02, contrast=1.08, sharpen=0.35, edge_sharpen=0.8, depth_outline=0.45, outline_depth=0.12)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "out" / "archers"))
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--anims", default=",".join(ANIMS))
    ap.add_argument("--ppm", type=float, default=CAM.ppm)
    ap.add_argument("--dirs", type=int, default=8)
    ap.add_argument("--elevation", type=float, default=CAM.elevation, help="camera angle; 30 = 2:1 isometric")
    ap.add_argument("--screen-facing", action="store_true",
                    help="row i faces i*360/N degrees on screen (games that pick a facing from screen heading)")
    ap.add_argument("--release-frame", type=int, default=5, help="attack frame on which the arrow leaves")
    ap.add_argument("--sun-elevation", type=float, default=LIGHT.sun_elevation,
                    help="higher = shorter shadow and a tighter frame (75+ for small atlases)")
    a = ap.parse_args()
    q = Quality(supersample=2, shadow_rays=1, ao_rays=1) if a.quick else Quality(supersample=5, shadow_rays=2, ao_rays=4)
    cam = Camera(ppm=a.ppm, elevation=a.elevation, margin_px=CAM.margin_px, screen_facing=a.screen_facing)
    for name in a.names or UNITS:
        t = time.time()
        anims = {n: ANIMS[n](a.release_frame) if n == "attack" else ANIMS[n]() for n in a.anims.split(",")}
        light = Light(**{**LIGHT.__dict__, "sun_elevation": a.sun_elevation})
        bake_character(name, build_archer(UNITS[name]), anims, a.out, directions=a.dirs, cam=cam, light=light,
                       quality=q, grade=GRADE, anchor=(0, 0, 0.78))
        print(f"{name}: {time.time() - t:.1f}s")


if __name__ == "__main__":
    main()
