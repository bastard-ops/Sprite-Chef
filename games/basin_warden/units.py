"""Basin Warden units as analytic models. x = forward, y = left, z = up, metres, origin on the ground."""
from __future__ import annotations

import math

import numpy as np

from bw import ik2, seg_box
from spritebaker import F_EMISSIVE, F_NO_SHADOW, Mat, Model, rot

E = F_EMISSIVE


def mats(look: str):
    g = look == "gritty"
    M = {}
    # Civic Guard: bone-white armour, teal glass, signal yellow
    if g:
        M["armor"] = Mat("chipped_paint", ["#d9cfb8", "#5d5348"], scale=0.35, spec=0.25, rough=0.6)
        M["armor2"] = Mat("metal_plates", ["#c9bea5", "#b0a48a"], scale=1.1, params=(0.9, 0, 0, 0), spec=0.2)
        M["yellow"] = Mat("chipped_paint", ["#e0a823", "#4a3c2a"], scale=0.3, spec=0.25)
        M["hazard"] = Mat("hazard", ["#e0a823", "#262320"], scale=0.35, spec=0.2)
        M["frame"] = Mat("riveted", ["#3d3d42", "#2a2a2e"], scale=0.5, spec=0.35, rough=0.5)
        M["steel"] = Mat("grime", ["#55555a", "#2e2c2a"], scale=0.5, spec=0.5, rough=0.4)
        M["dark"] = Mat("solid", ["#1e1d1f"], spec=0.15)
        M["glass"] = Mat("glass", ["#5fb8c2", "#173840"], spec=1.4, rough=0.08, wear=0)
        # Syndicate: oxblood + soot black, brass
        M["red"] = Mat("chipped_paint", ["#8c1d2c", "#3a2a26"], scale=0.35, spec=0.3)
        M["red2"] = Mat("rust", ["#6e1824", "#7a3a1e", "#2a1612"], scale=0.4, spec=0.25)
        M["black"] = Mat("metal_plates", ["#2a2629", "#201d20"], scale=1.0, params=(0.9, 0, 0, 0), spec=0.3)
        M["brass"] = Mat("grime", ["#a07a3a", "#4a3a22"], scale=0.4, spec=0.7, rough=0.35)
        M["magenta"] = Mat("chipped_paint", ["#8a2a64", "#36232e"], scale=0.35, spec=0.3)
        M["tyre"] = Mat("tyre", ["#1c1a19"], spec=0.05, rough=0.9, wear=0)
    else:
        M["armor"] = Mat("metal_plates", ["#f1ece2", "#e2dccd"], scale=1.2, params=(0.6, 0, 0, 0), spec=0.55, rough=0.3, wear=0.2)
        M["armor2"] = Mat("solid", ["#e6e1d6"], spec=0.6, rough=0.28, wear=0.2)
        M["yellow"] = Mat("solid", ["#f2b51c"], spec=0.6, rough=0.3, wear=0.2)
        M["hazard"] = Mat("hazard", ["#f2b51c", "#25262b"], scale=0.35, spec=0.5)
        M["frame"] = Mat("solid", ["#3a3f48"], spec=0.6, rough=0.3)
        M["steel"] = Mat("solid", ["#6d737c"], spec=0.9, rough=0.22)
        M["dark"] = Mat("solid", ["#1d2026"], spec=0.4, rough=0.3)
        M["glass"] = Mat("glass", ["#6fe6ef", "#103a44"], spec=1.8, rough=0.04, wear=0)
        M["red"] = Mat("metal_plates", ["#c0233f", "#a81d36"], scale=1.1, params=(0.6, 0, 0, 0), spec=0.7, rough=0.25, wear=0.2)
        M["red2"] = Mat("solid", ["#9e1c34"], spec=0.6, rough=0.3, wear=0.2)
        M["black"] = Mat("solid", ["#25222a"], spec=0.6, rough=0.28, wear=0.2)
        M["brass"] = Mat("solid", ["#d7a24a"], spec=1.0, rough=0.2)
        M["magenta"] = Mat("metal_plates", ["#b0307e", "#9a286c"], scale=1.1, params=(0.6, 0, 0, 0), spec=0.7, rough=0.25)
        M["tyre"] = Mat("tyre", ["#1d1d20"], spec=0.1, rough=0.8, wear=0)
    M["teal_glow"] = Mat("solid", ["#4fe6ef"])
    M["teal_hot"] = Mat("solid", ["#c8fcff"])
    M["orange_glow"] = Mat("solid", ["#ff8a3c"])
    M["orange_hot"] = Mat("solid", ["#ffe3a8"])
    M["red_glow"] = Mat("solid", ["#ff2a4a"])
    M["pink_glow"] = Mat("solid", ["#ff5fc0"])
    M["flash"] = Mat("solid", ["#fff2c0"])
    M["vents"] = Mat("vents", ["#2c2c30"], scale=0.4)
    M["grate"] = Mat("grate", ["#3a3a3c", "#0e0e10"], scale=0.4, params=(0.3, 0, 0, 0))
    return M


def flash_star(m: Model, M, pos, size=1.0, col="flash"):
    """Muzzle flash: a hot core and spikes, unlit."""
    x, y, z = pos
    m.ellipsoid((0.55 * size, 0.38 * size, 0.38 * size), M[col], pos=(x + 0.3 * size, y, z), flags=E | F_NO_SHADOW)
    m.ellipsoid((1.1 * size, 0.18 * size, 0.18 * size), M["orange_hot"], pos=(x + 0.8 * size, y, z), flags=E | F_NO_SHADOW)
    for a in (35, -35):
        r = rot(yaw=a)
        m.ellipsoid((0.7 * size, 0.1 * size, 0.1 * size), M["orange_glow"], pos=(x + 0.5 * size, y + 0.25 * size * np.sign(a), z),
                    rotation=r, flags=E | F_NO_SHADOW)


# ------------------------------------------------------------ STRIDER-9 walker

HIP_Z = 4.1
LEG_Y = 1.45


def walker_legs(look: str, phase: float = 0.0) -> Model:
    M = mats(look)
    m = Model("walker_legs")
    # pelvis
    with m.part("pelvis"):
        m.box((1.9, 2.2, 1.0), M["frame"], pos=(0, 0, HIP_Z + 0.1))
        m.box((1.5, 1.6, 0.5), M["armor2"], pos=(0, 0, HIP_Z + 0.75))
        m.prism(0.62, 3.3, M["steel"], sides=14, pos=(0, 0, HIP_Z))          # hip axle
        m.box((0.9, 0.6, 0.6), M["hazard"], pos=(-0.9, 0, HIP_Z + 0.2))
    stride, lift = 1.15, 0.7
    for side, off in ((1, 0.0), (-1, math.pi)):
        t = phase + off
        fx = stride * math.sin(t)
        fz = max(0.0, -math.cos(t)) * lift      # foot up while swinging forward
        hip = np.array([0.0, side * LEG_Y, HIP_Z])
        ankle = np.array([fx - 0.15, side * LEG_Y, 0.75 + fz])
        knee = ik2(hip, ankle, 2.25, 2.45, bend=1.0)
        y = side * LEG_Y
        with m.part("legs"):
            # hip actuator cap
            m.prism(0.75, 0.5, M["armor"], sides=16, pos=(0, side * (LEG_Y + 0.15), HIP_Z))
            m.prism(0.35, 0.56, M["yellow"], sides=12, pos=(0, side * (LEG_Y + 0.2), HIP_Z))
            # thigh: frame + armour plate
            seg_box(m, hip, knee, 0.75, 0.75, M["frame"])
            seg_box(m, hip + (knee - hip) * 0.1 + [0, side * 0.08, 0.12], hip + (knee - hip) * 0.85 + [0, side * 0.08, 0.12],
                    0.95, 0.55, M["armor"])
            m.sphere(0.5, M["steel"], pos=knee)
            m.prism(0.42, 0.95, M["dark"], sides=12, pos=knee)
            # shin and piston
            seg_box(m, knee, ankle, 0.6, 0.6, M["frame"])
            seg_box(m, knee + (ankle - knee) * 0.12 + [0.18, 0, 0], knee + (ankle - knee) * 0.8 + [0.18, 0, 0], 0.8, 0.45, M["armor2"])
            m.capsule(knee + [-0.45, 0, -0.2], ankle + [-0.35, 0, 0.35], 0.13, M["steel"])
            m.sphere(0.36, M["dark"], pos=ankle)
            # foot: flat pad, toes, heel spur
            foot_z = ankle[2] - 0.55
            m.box((1.9, 1.15, 0.36), M["frame"], pos=(ankle[0] + 0.25, y, foot_z + 0.18))
            m.wedge(1.0, 1.05, 0.42, 0.18, M["yellow"], pos=(ankle[0] + 0.85, y, foot_z + 0.36))
            m.box((0.7, 0.9, 0.3), M["armor2"], pos=(ankle[0] - 0.35, y, foot_z + 0.48))
    m.anchor = np.zeros(3)
    return m


def walker_torso(look: str, firing: bool = False) -> Model:
    M = mats(look)
    m = Model("walker_torso")
    z0 = HIP_Z + 1.0
    with m.part("hull"):
        m.prism(0.55, 0.6, M["dark"], sides=14, axis="z", pos=(0, 0, z0 - 0.1))     # waist ring
        m.ellipsoid((1.9, 1.75, 1.0), M["armor"], pos=(0.1, 0, z0 + 0.95))
        m.box((2.6, 2.6, 0.7), M["frame"], pos=(-0.2, 0, z0 + 0.45))
        m.ellipsoid((1.6, 1.5, 0.55), M["armor2"], pos=(-0.25, 0, z0 + 1.6))
        m.box((1.2, 1.2, 0.18), M["hazard"], pos=(-0.6, 0, z0 + 2.05))
        # cockpit canopy and visor slit
        m.ellipsoid((0.95, 0.85, 0.55), M["glass"], pos=(1.15, 0, z0 + 1.2))
        m.box((0.3, 1.2, 0.18), M["teal_glow"], pos=(1.85, 0, z0 + 0.85), flags=E)
        # back pack + mortar tube
        m.box((1.3, 1.8, 1.3), M["frame"], pos=(-1.75, 0, z0 + 0.9))
        m.box((1.0, 1.9, 0.25), M["vents"], pos=(-2.2, 0, z0 + 1.0))
        m.frustum(0.38, 0.32, 1.9, M["steel"], sides=12, axis="z", pos=(-1.75, 0.0, z0 + 2.0), rotation=rot(pitch=-20))
        m.prism(0.24, 0.3, M["dark"], sides=10, axis="z", pos=(-2.05, 0.0, z0 + 2.95))
        m.capsule((-1.3, -0.7, z0 + 1.8), (-1.3, -0.7, z0 + 3.4), 0.04, M["steel"])        # antenna
        m.sphere(0.09, M["red_glow"], pos=(-1.3, -0.7, z0 + 3.45), flags=E)
    # gatling arm on the left (+y): muzzle at (3.4, 2.7, 5.6)
    gy, gz = 2.6, 5.6
    with m.part("gatling"):
        m.box((1.2, 0.8, 1.0), M["armor"], pos=(0.0, 1.85, z0 + 0.75))
        m.sphere(0.55, M["frame"], pos=(0.0, gy, gz))
        m.box((1.7, 0.9, 0.95), M["yellow"], pos=(0.55, gy, gz))
        m.prism(0.42, 0.4, M["dark"], sides=14, axis="x", pos=(1.5, gy, gz))
        for k in range(6):
            a = k * math.tau / 6
            m.prism(0.09, 1.9, M["steel"], sides=8, axis="x", pos=(2.5, gy + 0.24 * math.cos(a), gz + 0.24 * math.sin(a)))
        m.prism(0.36, 0.18, M["frame"], sides=14, axis="x", pos=(3.2, gy, gz))
        m.box((0.9, 0.45, 0.45), M["dark"], pos=(0.2, gy, gz - 0.65))    # ammo feed
    # swarm missile pod on the right (-y)
    with m.part("pod"):
        m.box((1.0, 0.8, 0.9), M["frame"], pos=(-0.3, -1.85, z0 + 0.8))
        m.box((1.7, 1.25, 1.35), M["armor"], pos=(-0.35, -2.75, z0 + 1.4))
        m.box((0.2, 1.05, 1.15), M["dark"], pos=(0.55, -2.75, z0 + 1.4))
        for i in range(3):
            for j in range(2):
                m.prism(0.14, 0.08, M["red_glow"] if look == "clean" else M["steel"], sides=10, axis="x",
                        pos=(0.67, -2.42 - i * 0.33, z0 + 1.15 + j * 0.5))
        m.box((1.7, 0.12, 0.3), M["hazard"], pos=(-0.35, -3.4, z0 + 1.9))
    if firing:
        flash_star(m, M, (3.35, gy, gz), 1.0)
    m.anchor = np.zeros(3)
    return m


# ------------------------------------------------------------ hovertank

def tank_hull(look: str, pulse: int = 0) -> Model:
    M = mats(look)
    m = Model("tank_hull")
    zb = 0.85
    with m.part("hull"):
        prof = [(-3.6, 0.0), (3.2, 0.0), (4.1, 0.55), (3.3, 1.05), (-3.2, 1.15), (-3.7, 0.7)]
        m.extrude(prof, 3.0, M["armor"], pos=(0, 0, zb))
        m.extrude([(-3.3, 0.0), (2.9, 0.0), (3.6, 0.4), (2.8, 0.85), (-3.0, 0.9)], 4.2, M["frame"], pos=(0, 0, zb + 0.05))
        m.box((5.0, 2.3, 0.2), M["armor2"], pos=(-0.4, 0, zb + 1.2))
        m.box((1.1, 3.1, 0.6), M["vents"], pos=(-3.2, 0, zb + 0.9))
        m.box((0.25, 3.05, 0.25), M["hazard"], pos=(3.25, 0, zb + 1.0))
        m.box((0.2, 1.6, 0.14), M["teal_glow"], pos=(3.9, 0, zb + 0.45), flags=E)
    with m.mirrored("y"):
        with m.part("pods"):
            for px in (2.3, -2.4):
                m.ellipsoid((1.3, 0.75, 0.55), M["armor"], pos=(px, 2.15, zb + 0.35))
                m.prism(0.55, 0.3, M["dark"], sides=14, axis="z", pos=(px, 2.15, zb - 0.15))
                r = 0.48 if pulse == 0 else 0.56
                m.ellipsoid((r, r, 0.12), M["teal_hot"], pos=(px, 2.15, zb - 0.32), flags=E | F_NO_SHADOW)
                m.ellipsoid((r * 1.5, r * 1.5, 0.05), M["teal_glow"], pos=(px, 2.15, zb - 0.38), flags=E | F_NO_SHADOW)
            m.box((4.0, 0.18, 0.18), M["yellow"], pos=(0, 2.2, zb + 0.8))
    m.anchor = np.zeros(3)
    return m


def tank_turret(look: str, firing: bool = False) -> Model:
    M = mats(look)
    m = Model("tank_turret")
    zt = 2.05
    with m.part("turret"):
        pts = []
        for a in np.linspace(0, math.tau, 10, endpoint=False):
            pts += [(math.cos(a) * 1.55 - 0.2, math.sin(a) * 1.35, zt), (math.cos(a) * 1.1 - 0.35, math.sin(a) * 0.95, zt + 0.85)]
        m.convex(pts, M["armor"])
        m.prism(1.35, 0.3, M["dark"], sides=18, axis="z", pos=(-0.2, 0, zt - 0.1))
        m.box((0.9, 1.6, 0.5), M["frame"], pos=(-1.45, 0, zt + 0.35))
        m.box((0.5, 0.5, 0.35), M["glass"], pos=(0.5, -0.65, zt + 0.95))
        m.box((0.6, 0.12, 0.5), M["yellow"], pos=(-0.3, 1.25, zt + 0.35))
    with m.part("gun"):
        m.box((1.6, 1.15, 0.7), M["frame"], pos=(1.3, 0, zt + 0.45))
        for s in (1, -1):
            m.box((4.6, 0.22, 0.3), M["steel"], pos=(3.9, s * 0.3, zt + 0.5))
            for k in range(4):
                m.box((0.22, 0.34, 0.42), M["teal_glow"], pos=(2.5 + k * 0.95, s * 0.3, zt + 0.5), flags=E)
        m.box((0.5, 0.9, 0.42), M["dark"], pos=(6.15, 0, zt + 0.5))
    if firing:
        m.ellipsoid((1.0, 0.5, 0.5), M["teal_hot"], pos=(6.9, 0, zt + 0.5), flags=E | F_NO_SHADOW)
        m.ellipsoid((1.9, 0.2, 0.2), M["teal_glow"], pos=(7.6, 0, zt + 0.5), flags=E | F_NO_SHADOW)
    m.anchor = np.zeros(3)
    return m


# ------------------------------------------------------------ Ashwire raider hover-bike

def runner(look: str, pulse: int = 0) -> Model:
    M = mats(look)
    m = Model("runner")
    z = 1.1
    with m.part("bike"):
        m.ellipsoid((2.3, 0.75, 0.5), M["red"], pos=(0.1, 0, z + 0.3))
        m.wedge(1.6, 1.1, 0.55, 0.2, M["red2"], pos=(1.6, 0, z + 0.1))
        m.ellipsoid((0.7, 0.5, 0.25), M["glass"], pos=(1.15, 0, z + 0.75))
        m.box((1.4, 1.7, 0.25), M["black"], pos=(-1.2, 0, z + 0.25))
        m.prism(0.42, 0.9, M["dark"], sides=14, axis="x", pos=(-2.2, 0, z + 0.35))
        tl = 0.5 if pulse == 0 else 0.8
        m.ellipsoid((tl, 0.3, 0.3), M["orange_hot"], pos=(-2.7 - tl * 0.5, 0, z + 0.35), flags=E | F_NO_SHADOW)
        m.ellipsoid((0.5, 0.55, 0.06), M["pink_glow"], pos=(0.2, 0, z - 0.25), flags=E | F_NO_SHADOW)
        with m.mirrored("y"):
            m.box((0.5, 0.2, 0.2), M["brass"], pos=(1.4, 0.55, z + 0.4))   # bow guns
            m.prism(0.07, 0.9, M["steel"], sides=6, axis="x", pos=(2.0, 0.55, z + 0.4))
    with m.part("rider"):
        m.capsule((-0.3, 0, z + 0.7), (0.0, 0, z + 1.35), 0.32, M["black"])
        m.sphere(0.28, M["magenta"], pos=(0.15, 0, z + 1.65))
        m.box((0.12, 0.36, 0.12), M["teal_glow"], pos=(0.4, 0, z + 1.68), flags=E)
    m.anchor = np.zeros(3)
    return m


# ------------------------------------------------------------ Syndicate hauler

def brute(look: str, frame: int = 0) -> Model:
    M = mats(look)
    m = Model("brute")
    with m.part("chassis"):
        m.box((8.4, 3.2, 0.7), M["black"], pos=(0, 0, 1.25))
        # cab
        m.extrude([(1.8, 0), (4.4, 0), (4.6, 1.1), (3.6, 2.2), (1.8, 2.3)], 3.4, M["red"], pos=(0, 0, 1.55))
        m.box((0.2, 2.6, 0.55), M["glass"], pos=(4.0, 0, 3.15), rotation=rot(pitch=40))
        m.box((0.4, 3.0, 0.7), M["grate"], pos=(4.6, 0, 2.0))
        m.box((0.3, 3.5, 0.4), M["steel"], pos=(4.85, 0, 1.4))  # ram bar
        with m.mirrored("y"):
            m.prism(0.2, 1.6, M["steel"], sides=10, axis="z", pos=(1.9, 1.55, 3.7))
            m.sphere(0.14, M["red_glow"], pos=(4.55, 1.2, 2.2), flags=E)
        # bed + launcher
        m.box((5.6, 3.4, 0.9), M["red2"], pos=(-1.4, 0, 2.0))
        m.box((3.6, 2.6, 1.4), M["black"], pos=(-1.8, 0, 3.1), rotation=rot(pitch=-12))
        for i in range(3):
            for j in range(2):
                m.prism(0.28, 0.12, M["dark"], sides=10, axis="x", pos=(0.05, -0.8 + i * 0.8, 2.9 + j * 0.65 + 0.4), rotation=rot(pitch=-12))
        m.box((3.6, 0.2, 0.35), M["hazard"], pos=(-1.8, 1.4, 3.3), rotation=rot(pitch=-12))
    with m.part("wheels"):
        with m.mirrored("y"):
            for wx in (3.0, -0.6, -2.8):
                m.prism(0.95, 0.75, M["tyre"], sides=20, pos=(wx, 1.6, 0.95))
                m.prism(0.5, 0.8, M["steel"], sides=10, pos=(wx, 1.62, 0.95))
    m.anchor = np.zeros(3)
    return m


# ------------------------------------------------------------ Glasshound drone

def drone(look: str, frame: int = 0) -> Model:
    """Flies 12 m up; the anchor is its own centre (ground=False when baked)."""
    M = mats(look)
    m = Model("drone")
    with m.part("body"):
        m.sphere(0.95, M["black"], pos=(0, 0, 0))
        m.ellipsoid((0.55, 0.75, 0.4), M["glass"], pos=(0.62, 0, 0.12))
        m.ellipsoid((0.3, 0.42, 0.22), M["red_glow"], pos=(0.85, 0, 0.05), flags=E)
        m.box((0.9, 0.5, 0.3), M["red"], pos=(-0.3, 0, 0.88))
        m.prism(0.2, 0.9, M["steel"], sides=8, axis="x", pos=(0.9, 0, -0.45))   # chin gun
    spin = frame * math.tau / 16      # 4 frames x 22.5 deg = smooth with 4-fold rotor symmetry
    with m.part("ring"):
        for k in range(20):
            a = k * math.tau / 20
            seg_box(m, (math.cos(a) * 1.75, math.sin(a) * 1.75, 0), (math.cos(a + math.tau / 20) * 1.75, math.sin(a + math.tau / 20) * 1.75, 0),
                    0.28, 0.22, M["red"], extend=0.04)
        for k in range(4):
            a = spin + k * math.tau / 4
            seg_box(m, (math.cos(a) * 0.8, math.sin(a) * 0.8, 0.05), (math.cos(a) * 1.7, math.sin(a) * 1.7, 0.05), 0.42, 0.06, M["steel"])
            m.sphere(0.16, M["pink_glow"], pos=(math.cos(a + 0.4) * 1.75, math.sin(a + 0.4) * 1.75, 0.12), flags=E)
    m.anchor = np.zeros(3)
    return m


# ------------------------------------------------------------ depot turret

def turret(look: str) -> Model:
    M = mats(look)
    m = Model("turret")
    with m.part("base"):
        pts = []
        for a in np.linspace(0, math.tau, 8, endpoint=False):
            pts += [(math.cos(a) * 2.1, math.sin(a) * 2.1, 0), (math.cos(a) * 1.7, math.sin(a) * 1.7, 1.3)]
        m.convex(pts, M["black"], rotation=rot(yaw=22.5))
        m.prism(1.7, 0.2, M["hazard"], sides=16, axis="z", pos=(0, 0, 1.4))
    with m.part("head"):
        m.ellipsoid((1.35, 1.25, 1.0), M["red"], pos=(-0.1, 0, 2.1))
        m.box((1.0, 1.6, 0.5), M["black"], pos=(-0.9, 0, 2.3))
        m.ellipsoid((0.35, 0.5, 0.2), M["glass"], pos=(0.95, 0, 2.45))
        m.sphere(0.12, M["red_glow"], pos=(1.15, 0, 2.5), flags=E)
        with m.mirrored("y"):
            m.box((0.8, 0.35, 0.45), M["frame"], pos=(0.9, 0.55, 2.0))
            m.prism(0.12, 1.9, M["steel"], sides=8, axis="x", pos=(2.0, 0.55, 2.0))
            m.prism(0.17, 0.3, M["dark"], sides=8, axis="x", pos=(2.95, 0.55, 2.0))
    m.anchor = np.zeros(3)
    return m


# ------------------------------------------------------------ Velvet Goliath

def boss(look: str, phase: float = 0.0) -> Model:
    M = mats(look)
    m = Model("boss")
    hipz = 8.5
    with m.part("body"):
        m.ellipsoid((5.2, 4.6, 2.6), M["magenta"], pos=(0, 0, hipz + 3.2))
        m.box((6.5, 6.2, 1.6), M["black"], pos=(-0.4, 0, hipz + 1.6))
        m.ellipsoid((3.2, 3.0, 1.4), M["red2"], pos=(-0.6, 0, hipz + 5.2))
        m.ellipsoid((1.9, 2.2, 1.0), M["glass"], pos=(3.6, 0, hipz + 3.9))
        m.box((0.4, 3.0, 0.35), M["pink_glow"], pos=(4.95, 0, hipz + 3.0), flags=E)
        m.box((2.6, 5.0, 2.2), M["frame"], pos=(-4.4, 0, hipz + 3.0))
        m.box((2.0, 5.2, 0.35), M["brass"], pos=(-4.4, 0, hipz + 4.2))
        # rocket racks on top (rockets launch from z=17)
        with m.mirrored("y"):
            m.box((3.0, 1.7, 1.5), M["black"], pos=(-1.0, 1.6, hipz + 6.6))
            for i in range(3):
                for j in range(2):
                    m.prism(0.26, 0.1, M["red_glow"], sides=10, axis="x", pos=(0.55, 1.0 + i * 0.55, hipz + 6.25 + j * 0.6), flags=E)
            m.box((3.0, 0.2, 0.4), M["hazard"], pos=(-1.0, 2.5, hipz + 7.1))
            # arm cannons at +-6.6 lateral, 8 forward, z 12
            m.sphere(1.5, M["black"], pos=(0, 5.3, hipz + 3.5))
            m.box((5.0, 2.2, 2.2), M["magenta"], pos=(2.6, 6.6, hipz + 3.5))
            for k in range(3):
                a = k * math.tau / 3 + 0.5
                m.prism(0.28, 4.0, M["steel"], sides=8, axis="x", pos=(6.6, 6.6 + 0.55 * math.cos(a), hipz + 3.5 + 0.55 * math.sin(a)))
            m.prism(0.95, 0.4, M["brass"], sides=14, axis="x", pos=(5.2, 6.6, hipz + 3.5))
            m.sphere(0.25, M["pink_glow"], pos=(1.0, 7.75, hipz + 3.5), flags=E)
    stride = 2.8
    for side, off in ((1, 0.0), (-1, math.pi)):
        t = phase + off
        fx = stride * math.sin(t)
        fz = max(0.0, -math.cos(t)) * 1.4
        y = side * 3.6
        hip = np.array([-0.4, y, hipz])
        ankle = np.array([fx, y, 1.5 + fz])
        knee = ik2(hip, ankle, 4.9, 5.0, bend=-1.0)        # backward knee: a stalking strider
        with m.part("legs"):
            m.sphere(1.3, M["black"], pos=hip)
            seg_box(m, hip, knee, 1.5, 1.6, M["frame"])
            seg_box(m, hip + (knee - hip) * 0.15 + [0, 0, 0.3], hip + (knee - hip) * 0.85 + [0, 0, 0.3], 1.9, 1.0, M["magenta"])
            m.sphere(1.0, M["brass"], pos=knee)
            seg_box(m, knee, ankle, 1.2, 1.2, M["frame"])
            seg_box(m, knee + (ankle - knee) * 0.1 + [0.35, 0, 0], knee + (ankle - knee) * 0.75 + [0.35, 0, 0], 1.6, 0.8, M["red2"])
            m.sphere(0.8, M["dark"], pos=ankle)
            fz0 = ankle[2] - 1.2
            m.box((3.6, 2.4, 0.7), M["black"], pos=(ankle[0] + 0.5, y, fz0 + 0.35))
            for tdy in (-0.8, 0.8):
                m.wedge(1.4, 0.7, 0.7, 0.25, M["brass"], pos=(ankle[0] + 2.6, y + tdy, fz0))
    m.anchor = np.zeros(3)
    return m


# ------------------------------------------------------------ grid relay tower

def relay(look: str, frame: int = 0) -> Model:
    M = mats(look)
    m = Model("relay")
    with m.part("base"):
        pts = []
        for a in np.linspace(0, math.tau, 8, endpoint=False):
            pts += [(math.cos(a) * 6.2, math.sin(a) * 6.2, 0), (math.cos(a) * 5.4, math.sin(a) * 5.4, 1.4)]
        m.convex(pts, M["frame"], rotation=rot(yaw=22.5))
        m.prism(5.3, 0.3, M["hazard"], sides=24, axis="z", pos=(0, 0, 1.5))
        m.prism(4.2, 1.2, M["armor"], sides=16, axis="z", pos=(0, 0, 2.2))
    with m.part("tower"):
        for i, (r, h, z) in enumerate([(3.2, 6.0, 5.8), (2.5, 6.0, 11.8), (1.9, 5.0, 17.3), (1.3, 4.0, 21.8)]):
            m.prism(r, h, M["armor2"] if i % 2 else M["armor"], sides=8, axis="z", pos=(0, 0, z))
            m.prism(r + 0.25, 0.5, M["frame"], sides=8, axis="z", pos=(0, 0, z + h / 2))
            for k in range(8):
                a = k * math.tau / 8 + math.pi / 8
                m.box((0.15, 0.5, h * 0.7), M["teal_glow"], pos=(math.cos(a) * (r + 0.02), math.sin(a) * (r + 0.02), z),
                      rotation=rot(yaw=math.degrees(a)), flags=E)
        m.prism(0.5, 3.0, M["steel"], sides=10, axis="z", pos=(0, 0, 25.0))
    spin = frame * math.tau / 8 / 4     # 8 frames over a quarter turn (emitter has 4-fold symmetry)
    with m.part("emitter"):
        for k in range(4):
            a = spin + k * math.tau / 4
            seg_box(m, (0, 0, 26.5), (math.cos(a) * 3.0, math.sin(a) * 3.0, 27.5), 0.5, 0.4, M["frame"])
            m.sphere(0.45, M["teal_hot"], pos=(math.cos(a) * 3.1, math.sin(a) * 3.1, 27.6), flags=E)
        m.sphere(1.3, M["teal_glow"], pos=(0, 0, 28.0), flags=E | F_NO_SHADOW)
        m.sphere(0.8, M["teal_hot"], pos=(0, 0, 28.0), flags=E | F_NO_SHADOW)
    m.anchor = np.zeros(3)
    return m


# ------------------------------------------------------------ pickups and props

def cache(look: str, frame: int = 0) -> Model:
    M = mats(look)
    m = Model("cache")
    glow = [0.6, 0.85, 1.0, 0.85][frame % 4]
    with m.part("crate"):
        m.box((2.2, 1.6, 1.3), Mat("crate", ["#5b5f68", "#3a3d44"], scale=0.5, spec=0.3) if look != "gritty" else
              Mat("crate", ["#4f4a3e", "#2e2a24"], scale=0.5, spec=0.2), pos=(0, 0, 0.65))
        m.box((2.3, 1.7, 0.2), M["frame"], pos=(0, 0, 1.35))
        m.box((0.9, 0.06, 0.4), M["yellow"], pos=(0, -0.82, 0.8))
        m.box((2.32, 1.72, 0.12), Mat("solid", ["#4fe6ef"]).with_(colors=[tuple(int(c * glow) for c in (79, 230, 239))] if False else ["#4fe6ef"]),
              pos=(0, 0, 0.25 + 0.05 * frame), flags=E)
        m.box((0.4, 0.4, 0.1), M["teal_hot"], pos=(0, 0, 1.47), flags=E)
    m.anchor = np.zeros(3)
    return m


def cash(look: str, frame: int = 0) -> Model:
    """Energy cell token, spinning (8 frames = half a turn; it is symmetric)."""
    M = mats(look)
    m = Model("cash")
    a = frame * 180 / 8
    with m.at((0, 0, 1.1), rot(yaw=a)):
        m.prism(0.55, 0.3, M["brass"], sides=16, axis="y")
        m.prism(0.38, 0.34, Mat("solid", ["#ffb13f"]), sides=6, axis="y", flags=E)
        m.box((0.12, 0.36, 0.5), M["dark"])
    m.anchor = np.zeros(3)
    return m


def fix(look: str, frame: int = 0) -> Model:
    """Repair kit canister, spinning."""
    M = mats(look)
    m = Model("fix")
    a = frame * 360 / 8
    with m.at((0, 0, 1.0), rot(yaw=a)):
        m.box((1.0, 0.7, 0.9), M["armor"])
        m.box((0.7, 0.72, 0.2), Mat("solid", ["#7dff6a"]), flags=E)
        m.box((0.2, 0.72, 0.7), Mat("solid", ["#7dff6a"]), flags=E)
        m.box((0.5, 0.2, 0.15), M["frame"], pos=(0, 0, 0.55))
    m.anchor = np.zeros(3)
    return m


TRAFFIC = [("#f2c21c", "#2a2a2e"), ("#38d6e0", "#e8e4dc"), ("#eae4d6", "#c0233f")]


def traffic(look: str, variant: int = 0) -> Model:
    """Sky taxi / air car, flying; anchor at its centre."""
    M = mats(look)
    body, trim = TRAFFIC[variant]
    gl = look == "gritty"
    pb = Mat("chipped_paint" if gl else "solid", [body, "#3a3430"] if gl else [body], scale=0.35, spec=0.6, rough=0.3)
    pt = Mat("solid", [trim], spec=0.5, rough=0.35)
    m = Model("traffic")
    m.ellipsoid((2.4, 1.1, 0.6), pb)
    m.ellipsoid((1.1, 0.85, 0.45), M["glass"], pos=(0.4, 0, 0.45))
    m.box((3.4, 2.3, 0.15), pt, pos=(-0.2, 0, -0.25))
    with m.mirrored("y"):
        m.ellipsoid((0.7, 0.35, 0.3), M["frame"], pos=(-1.4, 1.25, -0.05))
        m.ellipsoid((0.25, 0.3, 0.2), M["orange_hot"], pos=(-2.05, 1.25, -0.05), flags=E)
        m.sphere(0.12, M["red_glow"], pos=(-2.35, 0.6, 0.1), flags=E)
        m.sphere(0.12, Mat("solid", ["#fff6d8"]), pos=(2.35, 0.45, 0.0), flags=E)
    m.anchor = np.zeros(3)
    return m


def palm(look: str) -> Model:
    m = Model("palm")
    bark = Mat("bark", ["#6a5240", "#3e2e22"], scale=0.3, spec=0.05)
    leaf = Mat("leaves", ["#3f7a3a", "#244a26", "#7aa04a"], scale=0.5, spec=0.15, wear=0)
    pts = [(0, 0, 0), (0.3, 0.1, 3), (0.8, 0.2, 6), (1.4, 0.3, 8.6)]
    for a, b in zip(pts, pts[1:]):
        m.capsule(a, b, 0.32 - 0.05 * pts.index(a), bark)
    top = np.array(pts[-1])
    m.sphere(0.5, bark, pos=top)
    for k in range(9):
        a = k * math.tau / 9 + 0.2
        d = np.array([math.cos(a), math.sin(a), 0])
        p1 = top + d * 1.6 + [0, 0, 0.5]
        p2 = top + d * 3.4 + [0, 0, -0.8 - 0.3 * (k % 2)]
        for p, q, w in ((top, p1, 0.9), (p1, p2, 0.7)):
            seg_box(m, p, q, w, 0.08, leaf)
    m.anchor = np.zeros(3)
    return m


def lamp(look: str) -> Model:
    M = mats(look)
    m = Model("lamp")
    m.prism(0.35, 0.5, M["frame"], sides=10, axis="z", pos=(0, 0, 0.25))
    m.prism(0.16, 8.5, M["steel"], sides=10, axis="z", pos=(0, 0, 4.6))
    with m.mirrored("y"):
        seg_box(m, (0, 0, 8.6), (0, 1.6, 9.0), 0.18, 0.18, M["steel"])
        m.box((0.6, 0.9, 0.25), M["frame"], pos=(0, 1.8, 9.0))
        m.box((0.45, 0.75, 0.1), Mat("solid", ["#ffd9a0"]), pos=(0, 1.8, 8.85), flags=E)
    m.box((0.08, 0.4, 0.6), M["hazard"], pos=(0.2, 0, 2.5))
    m.anchor = np.zeros(3)
    return m
