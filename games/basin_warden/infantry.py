"""Basin Warden infantry: robot infantry, soldiers, gangsters, rioters and civilians,
each armed and unarmed, posed with the Sprite-Chef humanoid rig.

Each character is one sheet in the game's atlas layout: 16 direction columns, one row per
animation frame. Rows: idle (1), walk (8), act (2: aim+fire for guns, wind-up+swing for
melee, flinch for unarmed), die (4)."""
from __future__ import annotations

import math

import numpy as np

import bw  # noqa: F401  (puts the repo on sys.path)

from spritebaker import F_EMISSIVE, F_NO_SHADOW, Mat, Model, rot
from spritebaker.rig import Body, Pose, Rig, lerp_pose

E = F_EMISSIVE
ANIMS = {"idle": (0, 1), "walk": (1, 8), "act": (9, 2), "die": (11, 4)}


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def frame(fwd, up=(0, 0, 1)):
    """Rotation with local x = fwd, z ~ up."""
    x = unit(fwd)
    z = np.asarray(up, float) - np.dot(up, x) * x
    if np.linalg.norm(z) < 1e-6:
        z = np.array([0, 0, 1.0])
    z = unit(z)
    return np.column_stack([x, np.cross(z, x), z])


def C(pattern, cols, scale=0.25, spec=0.1, rough=0.7, wear=0.2):
    return Mat(pattern, cols, scale=scale, spec=spec, rough=rough, wear=wear)


# ------------------------------------------------------------------ kits

KITS = {
    "robot": dict(robot=True, metal="#7a7c80", metal2="#4a4c52", trim="#c0233f", eye="#ff2a4a"),
    "soldier": dict(skin="#b88a6a", top=("camo_digital", ["#5a5e48", "#3e4234", "#7a7a5e"]), pants=("camo_digital", ["#5a5e48", "#3e4234", "#7a7a5e"]),
                    boots="#2a2620", head="helmet", helmet="#4a4e3a", vest="#3a3c30", band="#4fe6ef"),
    "gangster": dict(skin="#8a5a40", top=("solid", ["#1e1c22"]), pants=("solid", ["#2a2630"]), boots="#141216", head="hair",
                     hair="#141012", jacket_trim="#ff3fa4", shades=True, chain=True),
    "rioter": dict(skin="#c89a7a", top=("canvas", ["#6a2a2a"]), pants=("canvas", ["#3a4050"]), boots="#2a2420", head="hood",
                   hood="#3a3a40", bandana="#c8a030"),
    "civilian": dict(skin="#d8a888", top=("canvas", ["#4a7a9a"]), pants=("canvas", ["#5a5048"]), boots="#3a2a22", head="hair",
                     hair="#5a3a22", bag=True),
}
WEAPON = {"robot": "rifle", "soldier": "rifle", "gangster": "smg", "rioter": "bat", "civilian": "pistol"}


def mats(k):
    M = {"dark": Mat("solid", ["#1a1a1c"], spec=0.3, rough=0.4), "steel": Mat("grime", ["#5a5a60", "#2e2e30"], scale=0.1, spec=0.7, rough=0.35),
         "wood": Mat("wood_grain", ["#7a5a3a", "#4a3422"], scale=0.04, spec=0.2),
         "flash": Mat("solid", ["#fff0c0"]), "fire": Mat("solid", ["#ff9a3a"])}
    if k.get("robot"):
        M["metal"] = Mat("chipped_paint", [k["metal"], "#3a3434"], scale=0.08, spec=0.7, rough=0.35, wear=0.8)
        M["metal2"] = Mat("grime", [k["metal2"], "#26262a"], scale=0.08, spec=0.6, rough=0.4)
        M["trim"] = Mat("chipped_paint", [k["trim"], "#2a2224"], scale=0.08, spec=0.4)
        M["eye"] = Mat("solid", [k["eye"]])
        return M
    M["skin"] = Mat("solid", [k["skin"]], spec=0.15, rough=0.5, wear=0)
    M["top"] = C(k["top"][0], k["top"][1], scale=0.12, wear=0.1)
    M["pants"] = C(k["pants"][0], k["pants"][1], scale=0.12, wear=0.1)
    M["boots"] = Mat("solid", [k["boots"]], spec=0.3, rough=0.5)
    for key in ("helmet", "vest", "hair", "hood", "bandana", "jacket_trim", "band"):
        if key in k:
            M[key] = Mat("canvas" if key in ("vest", "hood", "bandana") else "solid", [k[key]], scale=0.1,
                         spec=0.5 if key == "hair" else 0.2, rough=0.5, wear=0.2)
    return M


# ------------------------------------------------------------------ body builders

def human(m, B, M, k):
    with m.at(*B["pelvis"][::-1]):
        m.ellipsoid((0.12, 0.16, 0.12), M["pants"])
    with m.at(*B["abdomen"][::-1]):
        m.ellipsoid((0.11, 0.15, 0.14), M["top"], pos=(0, 0, 0.05))
    with m.at(*B["chest"][::-1]):
        m.ellipsoid((0.13, 0.19, 0.17), M["top"], pos=(0, 0, 0.04))
        m.ellipsoid((0.10, 0.21, 0.07), M["top"], pos=(-0.01, 0, 0.13))
        if "vest" in M:
            m.box((0.30, 0.34, 0.34), M["vest"], pos=(0.0, 0, 0.03))
            m.box((0.06, 0.2, 0.12), M["dark"], pos=(0.16, 0.06, -0.02))
            m.box((0.04, 0.06, 0.04), M["band"], pos=(0.16, -0.1, 0.12), flags=E)
        if k.get("jacket_trim"):
            m.box((0.27, 0.02, 0.34), M["jacket_trim"], pos=(0.02, 0.0, 0.03))
        if k.get("chain"):
            m.capsule((0.12, 0.08, 0.14), (0.15, 0, 0.0), 0.012, Mat("solid", ["#e0b040"], spec=1.4, rough=0.2))
            m.capsule((0.15, 0, 0.0), (0.12, -0.08, 0.14), 0.012, Mat("solid", ["#e0b040"], spec=1.4, rough=0.2))
        if k.get("bag"):
            m.box((0.16, 0.28, 0.3), Mat("canvas", ["#7a5a3a"], scale=0.1), pos=(-0.2, 0, 0.0))
    with m.at(*B["neck"][::-1]):
        m.capsule((0, 0, -0.06), (0, 0, 0.06), 0.05, M["skin"])
    with m.at(*B["head"][::-1]):
        m.ellipsoid((0.105, 0.09, 0.12), M["skin"])
        h = k.get("head")
        if h == "helmet":
            m.ellipsoid((0.135, 0.125, 0.1), M["helmet"], pos=(-0.01, 0, 0.05))
            m.box((0.04, 0.17, 0.05), Mat("glass", ["#3a3a30", "#0a0a08"], spec=1.2, rough=0.1), pos=(0.1, 0, 0.0))
        elif h == "hood":
            m.ellipsoid((0.13, 0.115, 0.14), M["hood"], pos=(-0.025, 0, 0.02))
            m.ellipsoid((0.06, 0.085, 0.05), M["bandana"], pos=(0.07, 0, -0.06))
        elif h == "hair":
            m.ellipsoid((0.11, 0.095, 0.08), M["hair"], pos=(-0.015, 0, 0.06))
        if k.get("shades"):
            m.box((0.03, 0.16, 0.035), Mat("glass", ["#ff3fa4", "#100810"], spec=1.5, rough=0.05), pos=(0.095, 0, 0.02))
    for s in "lr":
        with m.at(*B[f"upper_arm_{s}"][::-1]):
            m.capsule((0, 0, -0.01), (0, 0, -0.27), 0.058, M["top"])
        with m.at(*B[f"forearm_{s}"][::-1]):
            m.capsule((0, 0, 0), (0, 0, -0.23), 0.048, M["top"] if k.get("head") in ("helmet", "hood") or k.get("jacket_trim") else M["skin"])
        with m.at(*B[f"hand_{s}"][::-1]):
            m.ellipsoid((0.04, 0.05, 0.06), M["skin"] if k.get("head") != "helmet" else M["dark"], pos=(0, 0, -0.04))
        with m.at(*B[f"thigh_{s}"][::-1]):
            m.capsule((0, 0, 0), (0, 0, -0.41), 0.085, M["pants"])
        with m.at(*B[f"shin_{s}"][::-1]):
            m.capsule((0, 0, 0), (0, 0, -0.36), 0.065, M["pants"])
            if k.get("head") == "helmet":
                m.box((0.1, 0.1, 0.12), M["vest"], pos=(0.05, 0, -0.02))   # knee pad
        with m.at(*B[f"foot_{s}"][::-1]):
            m.box((0.27, 0.11, 0.1), M["boots"], pos=(0.05, 0, -0.03))


def robot(m, B, M, k):
    with m.at(*B["pelvis"][::-1]):
        m.box((0.2, 0.3, 0.14), M["metal2"])
    with m.at(*B["abdomen"][::-1]):
        m.prism(0.07, 0.2, M["dark"], sides=10, axis="z", pos=(0, 0, 0.05))
        for i in range(3):
            m.box((0.12, 0.16 - i * 0.02, 0.03), M["metal2"], pos=(0, 0, 0.0 + i * 0.05))
    with m.at(*B["chest"][::-1]):
        m.convex([(x, y, z) for x in (-0.13, 0.15) for y in (-0.22, 0.22) for z in (-0.06, 0.2)] + [(0.2, 0, 0.0), (-0.16, 0, 0.18)], M["metal"])
        m.box((0.05, 0.2, 0.05), M["trim"], pos=(0.16, 0, 0.1))
        m.box((0.14, 0.24, 0.2), M["metal2"], pos=(-0.18, 0, 0.06))     # power pack
        m.box((0.02, 0.06, 0.06), M["eye"], pos=(-0.255, 0, 0.1), flags=E)
    with m.at(*B["head"][::-1]):
        m.box((0.18, 0.16, 0.15), M["metal"], pos=(0.0, 0, 0.0))
        m.box((0.04, 0.17, 0.035), M["eye"], pos=(0.09, 0, 0.01), flags=E)
        m.capsule((-0.05, 0.06, 0.07), (-0.08, 0.07, 0.2), 0.008, M["steel"])
    with m.at(*B["neck"][::-1]):
        m.prism(0.04, 0.12, M["dark"], sides=8, axis="z")
    for s in "lr":
        with m.at(*B[f"shoulder_{s}"][::-1]):
            m.sphere(0.085, M["metal"])
        with m.at(*B[f"upper_arm_{s}"][::-1]):
            m.capsule((0, 0, -0.02), (0, 0, -0.26), 0.038, M["metal2"])
            m.box((0.08, 0.08, 0.16), M["metal"], pos=(0.01, 0, -0.12))
        with m.at(*B[f"forearm_{s}"][::-1]):
            m.capsule((0, 0, 0), (0, 0, -0.23), 0.034, M["metal2"])
            m.box((0.08, 0.075, 0.15), M["trim"], pos=(0.01, 0, -0.1))
        with m.at(*B[f"hand_{s}"][::-1]):
            m.box((0.06, 0.07, 0.09), M["dark"], pos=(0, 0, -0.04))
        with m.at(*B[f"thigh_{s}"][::-1]):
            m.capsule((0, 0, 0), (0, 0, -0.4), 0.05, M["metal2"])
            m.box((0.12, 0.1, 0.26), M["metal"], pos=(0.02, 0, -0.17))
        with m.at(*B[f"shin_{s}"][::-1]):
            m.sphere(0.06, M["dark"])
            m.capsule((0, 0, 0), (0, 0, -0.35), 0.045, M["metal2"])
            m.box((0.1, 0.09, 0.22), M["metal"], pos=(0.03, 0, -0.14))
        with m.at(*B[f"foot_{s}"][::-1]):
            m.box((0.28, 0.12, 0.08), M["metal"], pos=(0.05, 0, -0.035))


def weapon(m, B, M, kind, p: Pose):
    e = p.extra
    Rr, hr = B["hand_r"]
    Rl, hl = B["hand_l"]
    grip_r = hr + Rr @ np.array([0, 0, -0.06])
    if kind in ("rifle", "smg"):
        fwd = unit(e.get("aim", (1, 0, 0)))
        R = frame(fwd)
        L = 0.85 if kind == "rifle" else 0.5
        with m.at(grip_r, R):
            m.box((L, 0.05, 0.08), M["dark"], pos=(L * 0.35, 0, 0.06))
            m.box((0.22, 0.05, 0.12), M["steel"], pos=(-0.08, 0, 0.03))                   # stock
            m.box((0.05, 0.04, 0.14), M["dark"], pos=(0.0, 0, -0.04))                     # grip
            m.box((0.07, 0.04, 0.16), M["steel"], pos=(0.12, 0, -0.06))                   # mag
            m.prism(0.016, 0.3, M["steel"], sides=6, axis="x", pos=(L * 0.35 + L / 2 + 0.12, 0, 0.07))
            if e.get("fire"):
                tip = L * 0.35 + L / 2 + 0.3
                m.ellipsoid((0.16, 0.07, 0.07), M["flash"], pos=(tip + 0.08, 0, 0.07), flags=E | F_NO_SHADOW)
                m.ellipsoid((0.3, 0.035, 0.035), M["fire"], pos=(tip + 0.2, 0, 0.07), flags=E | F_NO_SHADOW)
    elif kind == "pistol":
        fwd = unit(e.get("aim", (1, 0, -0.6)))
        with m.at(grip_r, frame(fwd)):
            m.box((0.2, 0.035, 0.06), M["dark"], pos=(0.07, 0, 0.04))
            m.box((0.05, 0.03, 0.1), M["dark"], pos=(0.0, 0, -0.01))
            if e.get("fire"):
                m.ellipsoid((0.12, 0.06, 0.06), M["flash"], pos=(0.25, 0, 0.04), flags=E | F_NO_SHADOW)
    elif kind == "bat":
        d = unit(e.get("bat", (0.3, -0.2, 1.0)))
        with m.at(grip_r, frame(d, (1, 0, 0) if abs(d[2]) > 0.9 else (0, 0, 1))):
            m.capsule((-0.05, 0, 0), (0.25, 0, 0), 0.022, M["dark"])
            m.capsule((0.25, 0, 0), (0.8, 0, 0), 0.04, M["wood"])
            for i in range(3):
                m.prism(0.006, 0.12, M["steel"], sides=4, axis="z", pos=(0.55 + i * 0.09, 0, 0))   # nails


# ------------------------------------------------------------------ poses

STAND = Pose(pelvis=(0, 0, -0.01), foot_l=(0.02, 0.12, 0), foot_r=(-0.02, -0.12, 0), foot_l_rot=(8, 0, 0), foot_r_rot=(-8, 0, 0),
             hand_l=(0.0, 0.27, 0.78), hand_r=(0.0, -0.27, 0.78), elbow_l=(-0.4, 0.6, 0), elbow_r=(-0.4, -0.6, 0))

RIFLE_HOLD = dict(hand_r=(0.16, -0.16, 1.05), hand_l=(0.46, -0.02, 1.12), elbow_l=(0, 1, -0.6), elbow_r=(-0.3, -1, -0.3),
                  extra={"aim": (1, 0.0, 0.15)})
RIFLE_AIM = dict(hand_r=(0.2, -0.12, 1.38), hand_l=(0.55, -0.06, 1.36), elbow_l=(0, 1, -0.8), elbow_r=(-0.2, -1, -0.3),
                 spine_rot=(-10, 4, 0), head_rot=(10, 6, 0), extra={"aim": (1, 0.08, 0.0)})
PISTOL_HOLD = dict(hand_r=(0.12, -0.24, 0.9), extra={"aim": (1, 0, -1.2)})
PISTOL_AIM = dict(hand_r=(0.55, -0.08, 1.38), hand_l=(0.48, -0.02, 1.32), elbow_l=(0, 1, -0.5), elbow_r=(0, -1, -0.5),
                  extra={"aim": (1, 0.1, 0.0)})
BAT_HOLD = dict(hand_r=(0.1, -0.25, 0.9), extra={"bat": (0.5, -0.3, 0.9)})


def held(kind, aim=False):
    if kind in ("rifle", "smg"):
        return RIFLE_AIM if aim else RIFLE_HOLD
    if kind == "pistol":
        return PISTOL_AIM if aim else PISTOL_HOLD
    if kind == "bat":
        return BAT_HOLD
    return {}


def walk(n, armed_kind, stride=0.26):
    out = []
    for i in range(n):
        ph = math.tau * i / n
        feet = {}
        for s, off, y in (("l", 0.0, 0.11), ("r", math.pi, -0.11)):
            a = ph + off
            x = stride * math.cos(a)
            lift = max(0.0, -math.sin(a))
            pitch = 30 * lift if math.cos(a) < 0.3 and lift > 0 else (-10 * (math.cos(a) - 0.6) / 0.4 if lift == 0 and math.cos(a) > 0.6 else 0)
            feet[s] = ((x, y, 0.11 * lift ** 1.2), (0, pitch, 0))
        bob = -0.04 - 0.025 * (1 + math.cos(2 * ph)) / 2
        sw = math.cos(ph)
        kw = dict(pelvis=(0.03, 0.012 * math.sin(ph), bob), pelvis_rot=(8 * sw, 4, 0), spine_rot=(-12 * sw, 3, 0), head_rot=(5 * sw, 0, 0),
                  foot_l=feet["l"][0], foot_l_rot=feet["l"][1], foot_r=feet["r"][0], foot_r_rot=feet["r"][1],
                  hand_r=(0.03 + 0.2 * sw, -0.26, 0.8 + 0.04 * abs(sw)), hand_l=(0.03 - 0.2 * sw, 0.26, 0.8 + 0.04 * abs(sw)))
        h = held(armed_kind)
        if h:
            kw.update({k: v for k, v in h.items() if k != "extra"})
            kw["spine_rot"] = (-4 * sw, 4, 0)
            kw["extra"] = dict(h.get("extra", {}))
            if armed_kind in ("bat", "pistol"):   # left arm still swings
                kw["hand_l"] = (0.03 - 0.2 * sw, 0.26, 0.8)
        out.append(STAND.with_(**kw))
    return out


def act(kind):
    if kind in ("rifle", "smg", "pistol"):
        a = STAND.with_(**held(kind, True), foot_l=(0.14, 0.13, 0), foot_r=(-0.12, -0.12, 0), foot_r_rot=(-30, 0, 0))
        b = a.with_(extra={**a.extra, "fire": True}, spine_rot=(-12, 2, 0))
        return [a, b]
    if kind == "bat":
        up = STAND.with_(hand_r=(-0.05, -0.2, 1.65), hand_l=(0.1, 0.25, 1.0), spine_rot=(-30, -6, 0), pelvis_rot=(-15, 0, 0),
                         foot_l=(0.16, 0.13, 0), foot_r=(-0.12, -0.13, 0), extra={"bat": (-0.6, -0.2, 0.6)}, elbow_r=(-0.3, -1, 0.5))
        down = up.with_(hand_r=(0.5, 0.05, 1.05), spine_rot=(30, 10, 0), pelvis_rot=(15, 0, 0), extra={"bat": (0.8, 0.5, -0.2)})
        return [up, down]
    # unarmed: hands up flinch / raised fist alternate
    a = STAND.with_(hand_l=(0.18, 0.16, 1.55), hand_r=(0.18, -0.16, 1.55), elbow_l=(0.3, 1, 0), elbow_r=(0.3, -1, 0),
                    spine_rot=(0, -8, 0), head_rot=(0, 12, 0))
    b = a.with_(pelvis=(-0.04, 0, -0.06), spine_rot=(0, -14, 0), head_rot=(0, 20, 0), hand_l=(0.2, 0.12, 1.45), hand_r=(0.2, -0.12, 1.45))
    return [a, b]


def die(kind):
    base = STAND.with_(**held(kind)) if held(kind) else STAND
    out = []
    for i, t in enumerate((0.15, 0.45, 0.8, 1.0)):
        out.append(base.with_(fall_pivot=(-0.15, 0, 0), fall_rot=(0, -88 * t ** 1.4, 0),
                              spine_rot=(0, -20 * t, 0), head_rot=(0, -25 * t, 0),
                              hand_l=(0.1 - 0.35 * t, 0.35 + 0.1 * t, 0.78 + 0.5 * t), hand_r=(0.1 - 0.3 * t, -0.35 - 0.1 * t, 0.8 + 0.4 * t),
                              foot_l=(0.05 + 0.15 * t, 0.14, 0.0), foot_r=(-0.02, -0.16, 0.0),
                              extra={**base.extra, "dropped": t > 0.4}))
    return out


def build_fn(who: str, armed: bool):
    k = KITS[who]
    M = mats(k)
    wk = WEAPON[who] if armed else None
    rig = Rig(Body(hip_height=0.95 if who != "robot" else 1.0))

    def build(p: Pose) -> Model:
        m = Model(f"{who}_{'armed' if armed else 'unarmed'}")
        B = rig.solve(p)
        (robot if k.get("robot") else human)(m, B, M, k)
        if wk and not p.extra.get("dropped"):
            weapon(m, B, M, wk, p)
        if any(abs(a) > 1e-6 for a in p.fall_rot):
            piv = np.asarray(p.fall_pivot, float)
            Rf = rot(*p.fall_rot)
            m.shapes = [s.transformed(np.eye(3), -piv).transformed(Rf, piv) for s in m.shapes]
            lo = min(s.bounds()[0][2] for s in m.shapes)
            m.shapes = [s.transformed(np.eye(3), np.array([0, 0, -min(lo, 0)])) for s in m.shapes]
        m.anchor = np.zeros(3)
        return m

    return build


def poses(who: str, armed: bool):
    wk = WEAPON[who] if armed else None
    idle = STAND.with_(**held(wk)) if wk else STAND
    return [idle] + walk(8, wk) + act(wk) + die(wk)


ROSTER = [(w, a) for w in ("robot", "soldier", "gangster", "rioter", "civilian") for a in (True, False)]
