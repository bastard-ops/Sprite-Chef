"""Example: a generic modern main battle tank, hull and turret as separate models.

Run:  python examples/tank.py [out_dir]
Writes hull + turret sheets (32 directions), a winter paint variant, and three
wreck kinds (16 directions).
"""
from __future__ import annotations

import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from spritebaker import (F_GROUND_SHADOW_ONLY, F_NO_CAMERA, Camera, Mat, Model, Quality, Weather, bake, rot)

TURRET_RING = (0.35, 0.0, 1.72)

PALETTES = {
    "woodland": ("#4b5320", "#7d7350", "#2c2a22"),
    "winter": ("#d9dcd6", "#9aa08f", "#4a4d45"),
    "desert": ("#b39a6b", "#8a744d", "#5e5139"),
}


def materials(palette: str):
    c = PALETTES[palette]
    return {
        "camo": Mat("camo_blotch", c, scale=2.4, spec=0.18, rough=0.65),
        "camo_dark": Mat("camo_blotch", [c[2], c[0]], scale=2.4, spec=0.12, rough=0.7),
        "plate": Mat("metal_plates", [c[0], c[1]], scale=1.0, params=(0.9, 0, 0, 0), spec=0.2),
        "steel": Mat("solid", ["#3c3c37"], spec=0.4, rough=0.4),
        "dark": Mat("solid", ["#22221f"], spec=0.1),
        "rubber": Mat("rubber", ["#1d1c1a"], spec=0.05, rough=0.9, wear=0.0),
        "wheel": Mat("road_wheel", ["#1d1c1a", c[0]], spec=0.15, wear=0.4),
        "track": Mat("track_links", ["#3b3631", "#2b2825", "#9a948a"], spec=0.35, rough=0.5),
        "grate": Mat("grate", ["#3a3a33", "#0e0e0d"], scale=0.6, params=(0.3, 0, 0, 0)),
        "vents": Mat("vents", [c[0]], scale=0.5),
        "glass": Mat("glass", ["#a9c3d6", "#3c4a58"], spec=1.5, rough=0.05, wear=0.0),
        "canvas": Mat("canvas", ["#5d5a3c"], scale=0.4, spec=0.02, wear=0.0),
        "drum": Mat("chipped_paint", [c[0], "#5a3f2a"], scale=0.25, spec=0.25),
        "wood": Mat("planks", ["#6b5236", "#4a3824"], scale=0.12),
        "tread": Mat("tread_plate", [c[0]], scale=0.6),
        "rust": Mat("rust", ["#3d3a33", "#6e3d1e", "#3c2312"], scale=0.4),
    }


# ------------------------------------------------------------------- hull

def running_gear(m: Model, M: dict):
    """One side (+y), mirrored to -y by the caller. ~115 shapes per side."""
    ty, tw, R = 1.40, 0.64, 0.46
    with m.part("track"):
        m.track(6.6, R, tw, M["track"], pos=(0.0, ty, R))
    outer = ty + tw / 2
    wheel_x = [-2.45 + i * 0.80 for i in range(7)]
    for i, wx in enumerate(wheel_x):
        with m.part("wheels"):
            with m.at((wx, outer - 0.06, 0.40)):
                m.prism(0.36, 0.16, M["wheel"], sides=20, params=(0.36, 0, 0, 0))
                m.prism(0.11, 0.07, M["steel"], sides=10, pos=(0, 0.09, 0))
                m.prism(0.05, 0.05, M["dark"], sides=8, pos=(0, 0.13, 0))
                for k in range(6):  # hub bolts
                    a = k * math.tau / 6
                    m.sphere(0.025, M["steel"], pos=(math.cos(a) * 0.15, 0.085, math.sin(a) * 0.15))
        with m.part("suspension"):
            m.box((0.55, 0.10, 0.10), M["steel"], pos=(wx + 0.22, ty - 0.38, 0.52), rotation=rot(pitch=-18))
            m.prism(0.08, 0.14, M["steel"], sides=10, pos=(wx + 0.45, ty - 0.42, 0.60))
            m.box((0.16, 0.12, 0.12), M["dark"], pos=(wx + 0.25, ty - 0.40, 0.92))
    with m.part("sprocket"):  # drive sprocket at the rear
        with m.at((-3.00, outer - 0.10, 0.62)):
            m.prism(0.34, 0.12, M["steel"], sides=20)
            m.prism(0.16, 0.10, M["dark"], sides=12, pos=(0, 0.08, 0))
            for k in range(12):
                a = k * math.tau / 12
                m.box((0.09, 0.14, 0.07), M["steel"], pos=(math.cos(a) * 0.37, 0, math.sin(a) * 0.37),
                      rotation=rot(pitch=-math.degrees(a)))
            for k in range(6):
                a = k * math.tau / 6 + 0.3
                m.sphere(0.03, M["steel"], pos=(math.cos(a) * 0.1, 0.13, math.sin(a) * 0.1))
    with m.part("idler"):  # front idler
        with m.at((3.00, outer - 0.08, 0.60)):
            m.prism(0.32, 0.14, M["wheel"], sides=20, params=(0.32, 0, 0, 0))
            m.prism(0.10, 0.08, M["steel"], sides=10, pos=(0, 0.08, 0))
            for k in range(5):
                a = k * math.tau / 5
                m.box((0.05, 0.03, 0.16), M["steel"], pos=(math.cos(a) * 0.19, 0.075, math.sin(a) * 0.19),
                      rotation=rot(pitch=-math.degrees(a)))
            m.box((0.45, 0.10, 0.10), M["steel"], pos=(-0.25, -0.18, 0.05), rotation=rot(pitch=10))
    with m.part("return_rollers"):
        for rx in (-1.6, -0.2, 1.2):
            with m.at((rx, ty - 0.05, 0.86)):
                m.prism(0.09, 0.18, M["rubber"], sides=12)
                m.prism(0.04, 0.22, M["steel"], sides=8)
    with m.part("shocks"):
        for sx in (-2.45, 1.75, 2.55):
            m.capsule((sx, ty - 0.30, 0.55), (sx + 0.25, ty - 0.30, 0.95), 0.045, M["dark"])


def build_hull(palette="woodland") -> Model:
    M = materials(palette)
    m = Model("tank_hull")

    with m.mirrored("y"):
        running_gear(m, M)

    with m.part("hull"):
        # lower hull between the tracks
        m.box((6.4, 2.2, 0.62), M["camo"], pos=(0, 0, 0.76))
        # lower front plate, sloped
        m.convex([(2.95, -1.1, 0.45), (2.95, 1.1, 0.45), (3.45, -1.1, 1.06), (3.45, 1.1, 1.06),
                  (2.9, -1.1, 1.06), (2.9, 1.1, 1.06), (2.9, -1.1, 0.45), (2.9, 1.1, 0.45)], M["camo"])
        # upper hull over the tracks
        m.box((5.6, 3.5, 0.70), M["camo"], pos=(-0.30, 0, 1.40))
        # glacis
        m.wedge(0.95, 3.5, 0.70, 0.12, M["camo"], pos=(2.97, 0, 1.05))
        # rear plate
        m.box((0.10, 3.3, 0.95), M["camo"], pos=(-3.12, 0, 1.25))
    with m.part("deck"):
        for gx in (-2.55, -1.85):
            for gy in (-0.75, 0.75):
                m.box((0.62, 1.15, 0.05), M["grate"], pos=(gx, gy, 1.77))
        m.box((0.4, 2.6, 0.05), M["vents"], pos=(-1.25, 0, 1.77))
        for hx in (-2.85, -1.55):
            m.capsule((hx, -1.3, 1.80), (hx, -1.1, 1.80), 0.025, M["steel"])
            m.capsule((hx, 1.1, 1.80), (hx, 1.3, 1.80), 0.025, M["steel"])
        # turret ring collar
        m.prism(1.05, 0.06, M["steel"], sides=28, axis="z", pos=(TURRET_RING[0], 0, 1.78))
    with m.part("driver"):
        m.prism(0.30, 0.06, M["plate"], sides=16, axis="z", pos=(2.35, 0.55, 1.78))
        for k in range(3):
            m.box((0.10, 0.16, 0.08), M["glass"], pos=(2.62, 0.38 + k * 0.17, 1.80), rotation=rot(pitch=-20))
    with m.mirrored("y"):
        with m.part("fenders"):
            m.box((6.9, 0.30, 0.04), M["camo"], pos=(-0.05, 1.62, 1.07))
            m.box((0.04, 0.30, 0.22), M["rubber"], pos=(3.40, 1.62, 0.95))
            m.box((0.04, 0.30, 0.25), M["rubber"], pos=(-3.40, 1.62, 0.93))
        with m.part("skirts"):
            for k in range(6):
                sx = -2.75 + k * 1.02
                m.box((0.98, 0.05, 0.48), M["camo"], pos=(sx, 1.79, 0.82))
                m.capsule((sx - 0.4, 1.82, 1.0), (sx + 0.4, 1.82, 1.0), 0.012, M["steel"])
        with m.part("lights"):
            with m.at((3.25, 1.35, 1.32)):
                m.box((0.12, 0.30, 0.20), M["steel"])
                m.prism(0.06, 0.06, M["glass"], sides=10, axis="x", pos=(0.07, -0.07, 0))
                m.prism(0.06, 0.06, M["glass"], sides=10, axis="x", pos=(0.07, 0.07, 0))
                m.capsule((0.12, -0.15, 0.12), (0.12, 0.15, 0.12), 0.015, M["steel"])
        with m.part("tow"):
            m.capsule((3.40, 0.85, 0.65), (3.55, 0.85, 0.62), 0.05, M["steel"])
            m.capsule((-3.20, 0.85, 0.70), (-3.32, 0.85, 0.68), 0.05, M["steel"])
        with m.part("stowage_box"):
            for k in range(3):
                m.box((0.9, 0.28, 0.32), M["plate"], pos=(-2.6 + k * 0.95, 1.62, 1.25))
                m.capsule((-2.95 + k * 0.95, 1.77, 1.30), (-2.25 + k * 0.95, 1.77, 1.30), 0.012, M["steel"])
        with m.part("tools"):
            m.capsule((0.2, 1.68, 1.12), (1.5, 1.68, 1.12), 0.04, M["dark"])
            m.box((0.5, 0.18, 0.03), M["wood"], pos=(1.8, 1.68, 1.11))
            m.capsule((2.05, 1.68, 1.11), (2.85, 1.68, 1.11), 0.02, M["wood"])

    # explosive reactive armour on the glacis and front skirts, each block its own part
    slope = math.degrees(math.atan2(0.58, 0.95))
    n = 0
    for row in range(2):
        for col in range(6):
            f = 0.22 + row * 0.42
            x, z = 2.5 + f * 0.95, 1.75 - f * 0.58
            with m.part(f"era_{n}"):
                m.box((0.36, 0.50, 0.08), M["camo"], pos=(x, -1.38 + col * 0.55, z + 0.03), rotation=rot(pitch=slope))
            n += 1
    for side in (1, -1):
        for row in range(2):
            for col in range(4):
                with m.part(f"era_{n}"):
                    m.box((0.40, 0.08, 0.22), M["camo"], pos=(2.4 - col * 0.44, side * 1.84, 0.70 + row * 0.25))
                n += 1

    with m.part("spare_links"):
        for k in range(5):
            m.box((0.12, 0.55, 0.30), M["track"].with_(pattern="tread_plate", colors=["#3b3631"], scale=0.3),
                  pos=(3.31, -1.2 + k * 0.6, 0.78), rotation=rot(pitch=-50))
    with m.part("rear"):
        m.box((0.05, 1.6, 0.40), M["grate"], pos=(-3.18, 0, 1.40))
        for dy in (-0.95, 0.95):
            m.prism(0.28, 0.85, M["drum"], sides=18, axis="y", pos=(-3.45, dy, 1.33))
            m.box((0.08, 0.9, 0.06), M["dark"], pos=(-3.20, dy, 1.08))
        m.capsule((-3.0, -1.4, 1.83), (-3.0, 1.4, 1.83), 0.03, M["dark"])
        m.box((0.7, 2.2, 0.08), M["canvas"], pos=(-0.95, 0, 1.79), rotation=rot(roll=2))
    m.mounts["turret"] = TURRET_RING
    return m


# ----------------------------------------------------------------- turret

def build_turret(palette="woodland") -> Model:
    M = materials(palette)
    m = Model("tank_turret")
    m.anchor = __import__("numpy").array(TURRET_RING, float)
    with m.at(TURRET_RING):
        with m.part("turret"):
            m.convex([(-1.5, -1.20, 0.0), (-1.5, 1.20, 0.0), (-1.5, -1.12, 0.72), (-1.5, 1.12, 0.72),
                      (1.15, -0.95, 0.0), (1.15, 0.95, 0.0), (1.00, -0.85, 0.72), (1.00, 0.85, 0.72),
                      (1.72, -0.36, 0.08), (1.72, 0.36, 0.08), (1.62, -0.36, 0.60), (1.62, 0.36, 0.60)], M["camo"])
            m.convex([(-1.5, -1.05, 0.08), (-1.5, 1.05, 0.08), (-1.5, -1.0, 0.70), (-1.5, 1.0, 0.70),
                      (-2.45, -0.95, 0.16), (-2.45, 0.95, 0.16), (-2.45, -0.90, 0.66), (-2.45, 0.90, 0.66)], M["camo"])
            m.prism(1.0, 0.12, M["dark"], sides=28, axis="z", pos=(0, 0, 0.0))
            m.box((1.3, 1.5, 0.03), M["plate"], pos=(-0.6, 0, 0.73))
            for k in range(4):
                m.capsule((-1.9 + k * 1.1, -0.95 if k % 2 else 0.95, 0.74), (-1.9 + k * 1.1, -0.95 if k % 2 else 0.95, 0.80), 0.04, M["steel"])
            m.box((0.5, 0.6, 0.06), M["vents"], pos=(-2.0, 0, 0.70))
        with m.part("mantlet"):
            m.box((0.40, 0.72, 0.52), M["camo"], pos=(1.80, 0, 0.34))
            m.capsule((1.65, -0.3, 0.62), (1.65, 0.3, 0.62), 0.04, M["canvas"])
        with m.part("gun"):
            gz = 0.36
            m.prism(0.085, 4.4, M["camo_dark"], sides=14, axis="x", pos=(2.0 + 2.2, 0, gz))
            m.prism(0.13, 0.75, M["camo_dark"], sides=16, axis="x", pos=(3.55, 0, gz))
            for bx in (2.4, 2.9, 4.6, 5.2):
                m.prism(0.098, 0.06, M["steel"], sides=14, axis="x", pos=(bx, 0, gz))
            m.prism(0.10, 0.22, M["dark"], sides=14, axis="x", pos=(6.25, 0, gz))
            m.prism(0.03, 0.40, M["dark"], sides=8, axis="x", pos=(1.95, 0.28, 0.42))
        with m.part("cupola"):
            with m.at((-0.55, -0.55, 0.72)):
                m.prism(0.33, 0.22, M["camo"], sides=18, axis="z", pos=(0, 0, 0.11))
                m.prism(0.27, 0.06, M["plate"], sides=18, axis="z", pos=(0, 0, 0.25))
                for k in range(7):
                    a = k * math.tau / 7
                    m.box((0.06, 0.14, 0.08), M["glass"], pos=(math.cos(a) * 0.33, math.sin(a) * 0.33, 0.14),
                          rotation=rot(yaw=math.degrees(a)))
                # roof machine gun
                m.box((0.12, 0.06, 0.25), M["dark"], pos=(0.15, 0.25, 0.38))
                m.prism(0.035, 0.95, M["dark"], sides=8, axis="x", pos=(0.45, 0.25, 0.52))
                m.box((0.35, 0.10, 0.12), M["dark"], pos=(0.1, 0.25, 0.52))
                m.box((0.15, 0.12, 0.14), M["drum"], pos=(0.1, 0.36, 0.48))
        with m.part("loader"):
            m.prism(0.28, 0.07, M["plate"], sides=16, axis="z", pos=(-0.45, 0.55, 0.76))
            m.capsule((-0.65, 0.35, 0.82), (-0.25, 0.35, 0.82), 0.02, M["steel"])
        with m.part("sight"):
            m.box((0.45, 0.38, 0.36), M["camo"], pos=(0.55, -0.62, 0.88))
            m.box((0.05, 0.28, 0.22), M["glass"], pos=(0.79, -0.62, 0.90))
            m.box((0.25, 0.30, 0.20), M["camo"], pos=(-0.30, 0.15, 0.82), rotation=rot(yaw=20))
            m.box((0.05, 0.18, 0.12), M["glass"], pos=(-0.17, 0.19, 0.84), rotation=rot(yaw=20))
        with m.mirrored("y"):
            with m.part("smoke"):
                for k in range(4):
                    m.prism(0.05, 0.30, M["dark"], sides=8, axis="x", pos=(0.75 + k * 0.03, 1.00 + k * 0.09, 0.58 + (k % 2) * 0.1),
                            rotation=rot(yaw=35, pitch=-25))
            with m.part("basket"):
                for z in (0.18, 0.62):
                    m.box((0.04, 1.9, 0.04), M["steel"], pos=(-2.95, 0, z))
                    m.box((0.5, 0.04, 0.04), M["steel"], pos=(-2.70, 0.95, z))
                m.box((0.04, 0.04, 0.46), M["steel"], pos=(-2.95, 0.95, 0.40))
                m.box((0.04, 0.04, 0.46), M["steel"], pos=(-2.95, 0.0, 0.40))
                m.box((0.35, 0.8, 0.35), M["canvas"], pos=(-2.72, 0.45, 0.40), rotation=rot(yaw=4))
            with m.part("antenna"):
                m.prism(0.05, 0.08, M["dark"], sides=8, axis="z", pos=(-2.1, 0.75, 0.70))
                m.capsule((-2.1, 0.75, 0.72), (-2.25, 0.85, 2.4), 0.012, M["dark"])
        # turret ERA cheeks
        n = 0
        for side in (1, -1):
            yaw = side * 55
            for row in range(2):
                for col in range(4):
                    f = (col + 0.5) / 4
                    x, y = 1.0 + f * 0.65, side * (0.85 - f * 0.48)
                    with m.part(f"era_t{n}"):
                        m.box((0.10, 0.18, 0.25), M["camo"], pos=(x + math.cos(math.radians(yaw)) * 0.05,
                                                                    y + math.sin(math.radians(yaw)) * 0.05,
                                                                    0.17 + row * 0.29), rotation=rot(yaw=yaw))
                    n += 1
    return m


# ------------------------------------------------------------------- main

def main(out_dir="out/tank", quick=False):
    out = Path(out_dir)
    hull, turret = build_hull(), build_turret()
    # the turret casts its ground shadow in the hull sheet (not its gun, which turns)
    hull_shadowed = build_hull()
    hull_shadowed.merge(turret, flags=F_NO_CAMERA | F_GROUND_SHADOW_ONLY,
                        parts=[p for p in dict.fromkeys(s.part for s in turret.shapes) if p not in ("gun", "antenna")])
    print(f"hull: {len(hull)} shapes, turret: {len(turret)} shapes")
    q = Quality(supersample=2, shadow_rays=1, ao_rays=1) if quick else Quality()
    cam = Camera(ppm=14)
    t = time.time()
    bake(hull_shadowed, out, "tank_hull", cam=cam, quality=q, mounts={"turret": TURRET_RING})
    bake(turret, out, "tank_turret", cam=cam, quality=q, ground=False, mounts={"muzzle": (6.4, 0, TURRET_RING[2] + 0.36)})
    print(f"woodland: {time.time() - t:.1f}s")

    # seasonal paint: a separate render with another palette and snow
    winter = Weather(dirt=0.25, snow=0.55, rain=0.0, edge_wear=0.3, dirt_color="#7d7468")
    wh, wt = build_hull("winter"), build_turret("winter")
    wh.merge(wt, flags=F_NO_CAMERA | F_GROUND_SHADOW_ONLY, parts=["turret", "mantlet", "cupola", "sight", "basket"])
    bake(wh, out, "tank_hull_winter", cam=cam, quality=q, weather=winter)
    bake(wt, out, "tank_turret_winter", cam=cam, quality=q, weather=winter, ground=False)

    # wrecks: separate geometry, broken up, 16 directions
    full = build_hull()
    full.merge(turret)
    for kind in ("burnt", "blown", "tracks_off"):
        removed = ("gun",) if kind == "blown" else ()
        w = full.wrecked(kind, seed=3, remove_parts=removed)
        if kind == "blown":  # the turret is thrown off to one side
            tur = [s for s in w.shapes if s.part in ("turret", "mantlet", "cupola", "sight", "loader", "basket", "smoke")]
            rest = [s for s in w.shapes if s.part not in ("turret", "mantlet", "cupola", "sight", "loader", "basket", "smoke")]
            import numpy as np
            R = rot(yaw=40, roll=-30)
            c = np.array(TURRET_RING)
            w.shapes = rest + [s.transformed(np.eye(3), -c).transformed(R, c + np.array([-1.2, 2.6, -1.0])) for s in tur]
        weather = Weather(burn=0.85 if kind != "tracks_off" else 0.45, dirt=0.6, edge_wear=0.2, rain=0.1)
        bake(w, out, f"tank_wreck_{kind}", directions=16, cam=cam, quality=q, weather=weather)
    print(f"total: {time.time() - t:.1f}s")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "out/tank", quick="--quick" in sys.argv)
