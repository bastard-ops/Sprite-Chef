"""Hand-built Alliance vehicles: tank, scout car, mining harvester.

Same footprint as the game's own models so hit radii and turret mounts still line up.
x forward, y left, z up (metres).
"""
from __future__ import annotations

import math

import fa_auto
from fa_common import mats
from spritebaker import Model, asset, rot

fa_auto.HAND.update({"tank", "bug", "harv"})

TEAMS = {"fed": {"args": {"team": "fed"}}, "cybrex": {"args": {"team": "cybrex"}}}


def tracks(m, M, length, y, width, radius, z0=0.0):
    with m.mirrored("y"):
        with m.part("tracks"):
            m.track(length, radius, width, M["track"], pos=(0, y, z0 + radius))
        with m.part("wheels"):
            n = 5
            for i in range(n):
                wx = -length / 2 + radius + i * (length - 2 * radius) / (n - 1)
                m.prism(radius * 0.72, width * 0.3, M["hub"], sides=16, axis="y", pos=(wx, y + width * 0.38, z0 + radius),
                        params=(radius * 0.72, 0, 0, 0))


# ------------------------------------------------------------------ tank
TANK_TURRET = (-0.2, 0.0, 1.45)


@asset("tank", directions=32, mounts={"turret": TANK_TURRET}, variants=TEAMS)
def tank(team="alliance"):
    M = mats(team)
    m = Model("tank")
    tracks(m, M, 4.6, 1.55, 0.78, 0.48)
    with m.part("hull"):
        # lower hull between the tracks, glacis, rear deck
        m.box((4.0, 2.2, 0.55), M["dark"], pos=(0, 0, 0.75))
        m.convex([(2.1, -1.3, 0.75), (2.1, 1.3, 0.75), (1.35, -1.3, 1.42), (1.35, 1.3, 1.42),
                  (-2.05, -1.3, 0.75), (-2.05, 1.3, 0.75), (-2.05, -1.3, 1.42), (-2.05, 1.3, 1.42)], M["shell"])
        m.convex([(2.35, -1.0, 0.55), (2.35, 1.0, 0.55), (2.1, -1.0, 0.95), (2.1, 1.0, 0.95),
                  (1.9, -1.0, 0.55), (1.9, 1.0, 0.55)], M["dark"])
        m.box((4.1, 2.64, 0.08), M["team"], pos=(-0.05, 0, 1.38))
    with m.mirrored("y"):
        with m.part("skirts"):
            m.convex([(2.3, 1.62, 1.12), (2.3, 2.0, 1.12), (2.45, 1.62, 0.7), (2.45, 2.0, 0.7),
                      (-2.3, 1.62, 1.12), (-2.3, 2.0, 1.12), (-2.3, 1.62, 0.62), (-2.3, 2.0, 0.62)], M["shell"])
            m.box((4.5, 0.12, 0.07), M["team"], pos=(0.0, 1.94, 1.12))
            for k in range(4):
                m.box((0.05, 0.02, 0.36), M["dark"], pos=(-1.6 + k * 1.05, 2.01, 0.88))
        with m.part("lights"):
            m.box((0.08, 0.26, 0.1), M["light"], pos=(2.12, 0.9, 1.0), rotation=rot(pitch=-40))
        with m.part("exhaust"):
            m.box((0.5, 0.36, 0.05), M["grate"], pos=(-1.75, 0.75, 1.44))
    with m.part("deck"):
        m.prism(0.95, 0.08, M["dark"], sides=24, axis="z", pos=(TANK_TURRET[0], 0, 1.44))
        m.box((0.6, 1.3, 0.05), M["vents"], pos=(-1.4, 0, 1.44))
        m.capsule((-2.15, -0.9, 1.2), (-2.15, 0.9, 1.2), 0.05, M["dark"])
    m.mounts["turret"] = TANK_TURRET
    return m


@asset("tank_turret", directions=32, ground=False, variants=TEAMS)
def tank_turret(team="alliance"):
    M = mats(team)
    m = Model("tank_turret")
    with m.part("turret"):
        # faceted turret: wide at the ring, sloped cheeks, flat roof
        m.convex([(1.15, -0.55, 0.05), (1.15, 0.55, 0.05), (0.75, -0.95, 0.05), (0.75, 0.95, 0.05),
                  (-1.0, -0.95, 0.05), (-1.0, 0.95, 0.05), (-1.25, -0.6, 0.05), (-1.25, 0.6, 0.05),
                  (0.85, -0.45, 0.72), (0.85, 0.45, 0.72), (0.55, -0.78, 0.78), (0.55, 0.78, 0.78),
                  (-0.95, -0.8, 0.78), (-0.95, 0.8, 0.78), (-1.15, -0.5, 0.72), (-1.15, 0.5, 0.72)], M["shell"])
        m.box((1.6, 1.62, 0.06), M["team"], pos=(-0.2, 0, 0.6))
        m.box((0.6, 1.4, 0.45), M["mid"], pos=(-1.4, 0, 0.42))   # bustle
        m.box((0.62, 1.42, 0.06), M["team"], pos=(-1.4, 0, 0.66))
    with m.part("gun"):
        m.box((0.5, 0.5, 0.42), M["dark"], pos=(1.05, 0, 0.42))
        m.prism(0.14, 2.6, M["gunmetal"], sides=14, axis="x", pos=(2.4, 0, 0.42))
        m.prism(0.19, 0.6, M["gunmetal"], sides=14, axis="x", pos=(1.6, 0, 0.42))
        m.box((0.36, 0.34, 0.3), M["gunmetal"], pos=(3.75, 0, 0.42))
        for yy in (-0.12, 0.12):
            m.box((0.22, 0.04, 0.2), M["dark"], pos=(3.75, yy * 1.6, 0.42))
    with m.part("roof"):
        m.prism(0.26, 0.14, M["mid"], sides=16, axis="z", pos=(-0.35, 0.38, 0.86))
        m.box((0.3, 0.26, 0.2), M["dark"], pos=(0.35, -0.48, 0.88))
        m.box((0.05, 0.2, 0.12), M["visor"], pos=(0.51, -0.48, 0.9))
        m.capsule((-0.95, -0.6, 0.78), (-0.95, -0.6, 2.0), 0.015, M["dark"])
        m.sphere(0.04, M["light"], pos=(-0.95, -0.6, 2.02))
        m.box((0.14, 0.1, 0.06), M["light"], pos=(0.75, 0.62, 0.8))
    return m


# ------------------------------------------------------------- scout car
BUG_Y = 1.12
BUG_TURRET = (0.55, 0.0, BUG_Y + 0.66)


def hexsec(x0, x1, r0, r1, zc, flat=0.6):
    pts = []
    for x, r in ((x0, r0), (x1, r1)):
        for k in range(6):
            a = math.pi / 6 + k * math.pi / 3
            pts.append((x, math.cos(a) * r, zc + math.sin(a) * r * flat))
    return pts


@asset("bug", directions=32, mounts={"turret": BUG_TURRET}, variants=TEAMS)
def bug(team="alliance"):
    M = mats(team)
    m = Model("bug")
    with m.part("hull"):
        m.convex(hexsec(-0.46, 1.6, 1.0, 1.0, BUG_Y), M["shell"])
        m.convex(hexsec(1.6, 2.65, 1.0, 0.6, BUG_Y), M["shell"])
        m.convex(hexsec(0.9, 1.1, 1.02, 1.02, BUG_Y), M["team"])
        m.box((0.08, 0.8, 0.62), M["mid"], pos=(-0.5, 0, BUG_Y))
        m.box((0.1, 0.86, 0.06), M["team_hazard"], pos=(-0.52, 0, BUG_Y + 0.34))
    with m.part("windows"):
        for yy in (-0.2, 0.0, 0.2):
            m.box((0.7, 0.17, 0.04), M["glass"], pos=(2.12, yy, BUG_Y + 0.44), rotation=rot(pitch=-11))
        for yy in (-0.36, 0.36):
            m.box((0.05, 0.16, 0.08), M["light"], pos=(2.64, yy, BUG_Y - 0.13))
        m.box((0.14, 0.76, 0.1), M["dark"], pos=(2.6, 0, BUG_Y - 0.33))
    with m.mirrored("y"):
        with m.part("wheels"):
            for wx in (0.0, 1.4):
                m.prism(0.48, 0.38, M["rubber"], sides=20, axis="y", pos=(wx, 0.86, 0.48))
                m.prism(0.22, 0.05, M["hub"], sides=12, axis="y", pos=(wx, 1.06, 0.48), params=(0.22, 0, 0, 0))
                m.box((0.66, 0.38, 0.08), M["dark"], pos=(wx, 0.86, BUG_Y - 0.06))
        with m.part("rails"):
            m.box((1.8, 0.08, 0.08), M["mid"], pos=(0.6, 0.9, BUG_Y + 0.29), rotation=rot(roll=-28))
    with m.part("roof"):
        m.prism(0.34, 0.12, M["dark"], sides=6, axis="z", pos=(BUG_TURRET[0], 0, BUG_Y + 0.6))
        m.box((0.5, 0.6, 0.04), M["grate"], pos=(-0.15, 0, BUG_Y + 0.6))
    m.mounts["turret"] = BUG_TURRET
    return m


@asset("bug_turret", directions=32, ground=False, variants=TEAMS)
def bug_turret(team="alliance"):
    M = mats(team)
    m = Model("bug_turret")
    with m.part("turret"):
        m.frustum(0.36, 0.26, 0.34, M["shell"], sides=6, pos=(0, 0, 0.17))
        m.box((0.2, 0.16, 0.14), M["team"], pos=(-0.05, -0.3, 0.15))
        m.prism(0.06, 0.85, M["gunmetal"], sides=10, axis="x", pos=(0.6, 0, 0.22))
        m.prism(0.045, 0.14, M["gunmetal"], sides=10, axis="x", pos=(1.08, 0, 0.22))
        m.box((0.18, 0.12, 0.1), M["dark"], pos=(0.2, 0, 0.3))
        m.capsule((-0.12, 0.1, 0.3), (-0.12, 0.1, 1.6), 0.012, M["dark"])
        m.sphere(0.035, M["light"], pos=(-0.12, 0.1, 1.62))
    return m


# --------------------------------------------------------------- harvester
@asset("harv", directions=32, variants=TEAMS)
def harv(team="alliance"):
    M = mats(team)
    m = Model("harv")
    with m.mirrored("y"):
        with m.part("wheels"):
            for wx in (-1.7, 0.0, 1.7):
                m.prism(0.7, 0.55, M["rubber"], sides=22, axis="y", pos=(wx, 1.45, 0.7))
                m.prism(0.32, 0.06, M["hub"], sides=14, axis="y", pos=(wx, 1.74, 0.7), params=(0.32, 0, 0, 0))
        with m.part("fenders"):
            m.box((5.0, 0.62, 0.08), M["dark"], pos=(0, 1.45, 1.46))
    with m.part("chassis"):
        m.box((5.0, 2.6, 0.8), M["mid"], pos=(0, 0, 1.2))
        m.box((5.02, 2.62, 0.16), M["team"], pos=(0, 0, 1.55))
    with m.part("cab"):
        m.box((0.9, 2.2, 1.3), M["shell"], pos=(1.25, 0, 2.2))
        m.convex([(1.7, -1.1, 1.55), (1.7, 1.1, 1.55), (2.4, -1.1, 1.55), (2.4, 1.1, 1.55),
                  (2.4, -1.1, 2.15), (2.4, 1.1, 2.15), (1.7, -1.1, 2.85), (1.7, 1.1, 2.85)], M["shell"])
        for yy in (-0.69, 0.0, 0.69):
            m.convex([(1.74, yy - 0.3, 2.78), (1.74, yy + 0.3, 2.78), (2.36, yy - 0.3, 2.2), (2.36, yy + 0.3, 2.2),
                      (1.73, yy - 0.3, 2.77), (2.35, yy + 0.3, 2.19)], M["glass"])
        m.box((0.14, 2.24, 0.14), M["team"], pos=(1.7, 0, 2.86))
        for yy in (-0.8, 0.8):
            m.box((0.05, 0.3, 0.12), M["light"], pos=(2.42, yy, 1.9))
    with m.part("hopper"):
        m.box((2.6, 2.4, 1.4), M["shell"], pos=(-0.9, 0, 2.3))
        m.box((2.4, 2.2, 0.05), M["grate"], pos=(-0.9, 0, 3.01))
        m.box((2.62, 2.42, 0.1), M["team_hazard"], pos=(-0.9, 0, 2.95))
        for (x, y, s) in ((-0.5, 0.6, 1.0), (-1.2, -0.3, 0.8), (-0.3, -0.5, 0.9), (-1.5, 0.5, 0.7)):
            m.convex([(x, y, 3.0), (x + 0.3 * s, y + 0.15 * s, 3.0), (x - 0.1 * s, y + 0.3 * s, 3.0),
                      (x + 0.05 * s, y + 0.12 * s, 3.0 + 0.8 * s)], M["crystal"])
    with m.part("drill"):
        m.convex([(2.9, -1.3, 0.25), (2.9, 1.3, 0.25), (2.6, -1.3, 0.95), (2.6, 1.3, 0.95),
                  (2.35, -1.3, 0.95), (2.35, 1.3, 0.95), (2.35, -1.3, 0.45), (2.35, 1.3, 0.45)], M["dark"])
        for yy in (-0.9, -0.3, 0.3, 0.9):
            m.frustum(0.13, 0.01, 0.45, M["gunmetal"], sides=8, axis="x", pos=(3.12, yy, 0.42))
    with m.part("exhaust"):
        for yy in (-0.9, 0.9):
            m.prism(0.12, 0.9, M["dark"], sides=10, axis="z", pos=(0.55, yy, 3.1))
    return m
