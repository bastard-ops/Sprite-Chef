"""Every Frontier Aegis model, converted from the game's own primitive lists.

tools/extract_models.js dumps each model (per team palette) from the game page into
fa_models.json as boxes, cylinders, spheres, cones, tori and polyhedra with a colour.
This file turns those into Sprite-Chef shapes and gives each colour a real material
(panelled armour, team paint, rubber, glass, glowing lights) by its role in the palette.
Hand-built models in the other model files replace these where they exist (HAND below).

Three.js space (x left, y up, z forward) maps to baker space (x forward, y left, z up).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from fa_common import mats
from spritebaker import Mat, Model, Weather, asset
from spritebaker import native
from spritebaker.model import Shape, hull_planes

DATA = json.loads((Path(__file__).with_name("fa_models.json")).read_text())
PAL = DATA["palettes"]
P3 = np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0]], float)  # three -> baker

# --------------------------------------------------------------- what to bake
BUILDINGS = {"hub", "barracks", "factory", "bunker", "gun", "turret", "extractor", "oda", "citadel", "eturret",
             "reactor", "boremine", "refinery", "lab", "spire", "wall", "shield", "relic", "clonelab", "sandbag",
             "flak", "ospace", "nest", "zvat", "rbay", "repst", "rmg", "rtur", "atur", "stur"}
AIR = {"gunship", "dropship", "qd_r", "qd_k", "qd_b", "qd_n", "qd_ra", "qd_ka", "qd_ba", "qd_na"}
SKIP = {"civ", "civm", "civt", "imgt", "cmd", "commando"}   # interiors and heroes keep their meshes
LINEAR = {"wall", "sandbag"}
# the game scales these buildings up (BT[k].bs); sprites are baked at the final size
BS = {k: 1.8 for k in ("hub", "barracks", "factory", "lab", "refinery", "reactor", "boremine", "citadel",
                       "clonelab", "relic", "oda", "ospace", "extractor")}
BS["refinery"] = 2.7                                # placed along lines: need more headings
ENEMY_FED = {"raider", "sabo", "brute", "hover", "strider", "gunship", "adept", "herald", "citadel", "eturret",
             "spire", "dropship"}
ENEMY_CYB = {"drone", "ripper", "sentinel", "cybermind", "gunship", "citadel", "eturret", "dropship", "raider"}
MONSTER = {"mutant": "old", "czombie": "old", "abot": "old", "triarii": "old", "secbot": "old", "nest": "old",
           "zvat": "old", "rbay": "old", "relic": "old", "clone": "clone", "clonelab": "clone"}
ALLIANCE_SKIP = {"raider", "sabo", "brute", "adept", "herald", "drone", "ripper", "sentinel", "cybermind", "spire",
                 "dropship", "mutant", "czombie", "abot", "triarii", "secbot", "nest", "zvat", "rbay", "relic",
                 "clone"}


def palettes_for(name: str) -> list[str]:
    if name in MONSTER:
        return [MONSTER[name]] + (["alliance"] if name in ("clonelab", "clone") else [])
    out = [] if name in ALLIANCE_SKIP else ["alliance"]
    if name in ENEMY_FED:
        out.append("fed")
    if name in ENEMY_CYB:
        out.append("cybrex")
    return out


# --------------------------------------------------------------- materials
SPECIAL = {
    "#22272e": Mat("solid", ["#22272e"], spec=0.6, rough=0.3),
    "#2c5d86": Mat("glass", ["#7fb6dd", "#1f3550"], spec=1.6, rough=0.05, wear=0.0),
    "#23407a": Mat("grate", ["#20366e", "#0d1630"], scale=0.35, params=(0.1, 0, 0, 0), spec=1.2, rough=0.15, wear=0),
    "#b09a6a": Mat("sandbag", ["#b09a6a", "#8a7650"], scale=0.5, spec=0.02, rough=0.95, wear=0),
    "#a38c5c": Mat("sandbag", ["#a38c5c", "#7d6a46"], scale=0.5, spec=0.02, rough=0.95, wear=0),
    "#5ef0ff": Mat("solid", ["#7ff6ff"], spec=1.5, rough=0.1, wear=0.0),
    "#46e0d0": Mat("solid", ["#5ff0e0"], spec=1.2, rough=0.1, wear=0.0),
    "#8c8a84": Mat("concrete", ["#8c8a84", "#77756f"], scale=1.2, spec=0.05, rough=0.9),
    "#b8b4aa": Mat("stone_block", ["#b8b4aa", "#9e9a90"], scale=1.0, spec=0.05, rough=0.9),
    "#56606c": Mat("riveted", ["#56606c", "#48515c"], scale=0.6, spec=0.3, rough=0.5),
}


def role_materials(team: str, small: bool, building: bool):
    p = PAL[team]
    M = mats(team) if team in ("alliance", "fed", "cybrex", "old", "clone") else None
    roles = {}
    plate = 2.0 if building else 1.2
    roles[p["W"]] = M["shell_plain"] if small else Mat("metal_plates", [p["W"], _mix(p["W"], "#8a929a", 0.12)],
                                                        scale=plate, params=(0.6, 0, 0, 0), spec=0.35, rough=0.4)
    roles[p["C"]] = M["team"]
    roles[p["D"]] = M["dark"]
    roles[p["M"]] = Mat("solid", [p["M"]], spec=0.3, rough=0.5) if small else \
        Mat("riveted", [p["M"], _mix(p["M"], "#000000", 0.15)], scale=0.6, spec=0.3, rough=0.5)
    roles[p["V"]] = Mat("glass", [p["V"], _mix(p["V"], "#000000", 0.55)], spec=2.0, rough=0.05, wear=0.0)
    roles[p["A"]] = Mat("solid", [_mix(p["A"], "#ffffff", 0.25)], spec=1.0, rough=0.1, wear=0.0)
    return roles


def _mix(a: str, b: str, t: float) -> str:
    ca = np.array([int(a[i:i + 2], 16) for i in (1, 3, 5)], float)
    cb = np.array([int(b[i:i + 2], 16) for i in (1, 3, 5)], float)
    c = ca * (1 - t) + cb * t
    return "#" + "".join(f"{int(round(v)):02x}" for v in c)


def material(c: str, roles: dict, cache: dict) -> Mat:
    if c in roles:
        return roles[c]
    if c in SPECIAL:
        return SPECIAL[c]
    if c not in cache:
        cache[c] = Mat("solid", [c], spec=0.3, rough=0.5)
    return cache[c]


# --------------------------------------------------------------- geometry
def euler_xyz(r):
    x, y, z = r
    cx, sx, cy, sy, cz, sz = math.cos(x), math.sin(x), math.cos(y), math.sin(y), math.cos(z), math.sin(z)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rx @ Ry @ Rz   # three.js default order 'XYZ'


def ring(r, y, n, t0=0.0, tl=math.tau):
    full = abs(tl - math.tau) < 1e-6
    k = n if full else n + 1
    return [(r * math.sin(t0 + tl * i / n), y, r * math.cos(t0 + tl * i / n)) for i in range(k)]


def local_points(g, a):
    """Vertices (three.js local space) of a convex primitive."""
    if g == "box":
        w, h, d = a[0] / 2, a[1] / 2, a[2] / 2
        return [(x, y, z) for x in (-w, w) for y in (-h, h) for z in (-d, d)]
    if g == "cyl":
        rt, rb, h = a[0], a[1], a[2]
        n = int(a[3]) if len(a) > 3 else 8
        t0 = a[6] if len(a) > 6 else 0.0
        tl = a[7] if len(a) > 7 else math.tau
        if n >= 10:
            n = 20
        pts = ring(max(rt, 1e-3), h / 2, n, t0, tl) + ring(max(rb, 1e-3), -h / 2, n, t0, tl)
        if abs(tl - math.tau) > 1e-6:
            pts += [(0, h / 2, 0), (0, -h / 2, 0)]
        return pts
    if g == "cone":
        r, h, n = a[0], a[1], int(a[2]) if len(a) > 2 else 8
        if n >= 10:
            n = 20
        return ring(r, -h / 2, n) + [(0, h / 2, 0)]
    if g == "sph":   # partial sphere (dome)
        r = a[0]
        p0, pl = (a[3], a[4]) if len(a) > 4 else (0, math.tau)
        t0, tl = (a[5], a[6]) if len(a) > 6 else (0, math.pi)
        pts = []
        for i in range(6):
            th = t0 + tl * i / 5
            for j in range(16):
                ph = p0 + pl * j / 16
                pts.append((-r * math.cos(ph) * math.sin(th), r * math.cos(th), r * math.sin(ph) * math.sin(th)))
        return pts
    if g == "oct":
        r = a[0]
        return [(r, 0, 0), (-r, 0, 0), (0, r, 0), (0, -r, 0), (0, 0, r), (0, 0, -r)]
    if g == "dod":
        r = a[0]
        t = (1 + 5 ** 0.5) / 2
        v = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        v += [(0, s1 / t, s2 * t) for s1 in (-1, 1) for s2 in (-1, 1)]
        v += [(s1 / t, s2 * t, 0) for s1 in (-1, 1) for s2 in (-1, 1)]
        v += [(s1 * t, 0, s2 / t) for s1 in (-1, 1) for s2 in (-1, 1)]
        k = r / math.sqrt(3)
        return [(x * k, y * k, z * k) for x, y, z in v]
    raise ValueError(g)


def add_part(m: Model, q: dict, mat: Mat, off=np.zeros(3), sc=1.0):
    g, a = q["g"], q["a"]
    R = euler_xyz(q["r"])
    s = np.array(q["s"], float) * sc
    t = np.array(q["p"], float) * sc + off
    A = R @ np.diag(s)

    def to_b(v):
        return P3 @ (A @ np.asarray(v, float) + t)

    if g == "sph" and (len(a) <= 3 or (abs(a[4] - math.tau) < 1e-6 and abs(a[6] - math.pi) < 1e-6)):
        Rb = P3 @ R @ P3.T
        radii = a[0] * np.array([s[2], s[0], s[1]])
        sh = Shape(native.SH_ELLIPSOID, mat, "", 0, a=np.zeros(3), b=radii, R=np.eye(3))
        m._add(sh, P3 @ t, Rb)
        return
    if g == "torus":
        Rr, tube = a[0], a[1]
        n = max(10, int(a[3]) if len(a) > 3 else 18)
        k = float(np.cbrt(abs(np.linalg.det(A)))) or 1.0
        pts = [to_b((Rr * math.cos(math.tau * i / n), Rr * math.sin(math.tau * i / n), 0)) for i in range(n)]
        for i in range(n):
            m.capsule(pts[i], pts[(i + 1) % n], tube * k, mat)
        return
    pts = np.array([to_b(v) for v in local_points(g, a)])
    if np.ptp(pts, axis=0).min() < 1e-4:   # flat: give it a hair of thickness
        pts = np.vstack([pts, pts + np.array([0, 0, 2e-3])])
    sh = Shape(native.SH_CONVEX, mat, "", 0, planes=hull_planes(pts), verts=pts)
    m._add(sh, (0, 0, 0), None)


def build(name: str, team: str, which: str = "b") -> Model:
    d = DATA["models"][name][team]
    parts = d[which]
    sc = (d["sc"] if which == "b" else 1.0) * BS.get(name, 1.0)
    m = Model(name + ("_turret" if which == "h" else ""))
    allp = d["b"] + d["h"]
    ys = [q["p"][1] * (d["sc"]) for q in d["b"]] or [0]
    small = (max(ys) < 3.6 and name not in BUILDINGS and len(parts) > 0 and _span(d["b"]) < 2.2)
    roles = role_materials(team, small, name in BUILDINGS)
    cache = {}
    with m.part("body" if which == "b" else "turret"):
        for q in parts:
            add_part(m, q, material(q["c"], roles, cache), sc=sc)
    return m


def _span(parts):
    xs = [abs(q["p"][0]) + max(q["s"]) for q in parts] + [abs(q["p"][2]) + max(q["s"]) for q in parts]
    return max(xs) if xs else 0


def mount_of(name, team):
    hp = DATA["models"][name][team]["hp"]
    return tuple(P3 @ np.array(hp, float) * BS.get(name, 1.0)) if hp else None


# --------------------------------------------------------------- registration
HAND: set[str] = set()   # filled by hand-model files that import this module


def register(group: str):
    """group 'units' or 'buildings': register every converted model of that group."""
    for name in DATA["models"]:
        if name in SKIP or name in HAND:
            continue
        is_b = name in BUILDINGS or name == "dropship"
        if (group == "buildings") != is_b:
            continue
        dirs = 16 if name in LINEAR else (8 if is_b and name not in {"gun", "turret", "eturret", "flak", "rmg",
                                                                        "rtur", "atur", "stur", "repst",
                                                                        "ospace", "dropship"} else 32)
        ground = name not in AIR
        for team in palettes_for(name):
            if team not in DATA["models"][name]:
                continue
            suffix = "" if team == "alliance" else "_" + team
            hp = mount_of(name, team)
            mounts = {"turret": hp} if hp and DATA["models"][name][team]["h"] else None
            _reg(name + suffix, name, team, "b", dirs, ground, mounts)
            if DATA["models"][name][team]["h"]:
                _reg(name + "_turret" + suffix, name, team, "h", 32, False, None)


def _reg(asset_name, name, team, which, dirs, ground, mounts):
    def fn(_n=name, _t=team, _w=which):
        return build(_n, _t, _w)
    fn.__name__ = "fa_" + asset_name
    weather = None if ground else Weather(dirt=0.0, edge_wear=0.25, rain=0.0)   # aircraft: no ground dust
    asset(asset_name, directions=dirs, ground=ground, mounts=mounts, weather=weather)(fn)
