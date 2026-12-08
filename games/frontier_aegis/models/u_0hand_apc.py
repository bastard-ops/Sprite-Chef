"""Six-wheeled APC with a hexagonal armoured hull and a roof turret (separate sheet)."""
from __future__ import annotations

import math

from fa_common import mats
import fa_auto

fa_auto.HAND.update({'apc'})
from spritebaker import Model, asset, rot

Y = 1.6                    # hull centre height
TURRET = (0.6, 0.0, Y + 0.95)


def hexa(r, half_len):
    """Hexagonal hull cross-section (y,z), flattened like the game's (scale .6 vertically)."""
    pts = []
    for k in range(6):
        a = math.pi / 6 + k * math.pi / 3
        pts.append((math.cos(a) * r, math.sin(a) * r * 0.6))
    return pts


def hull_section(m, M, x0, x1, r0, r1, mat):
    pts = []
    for x, r in ((x0, r0), (x1, r1)):
        for (yy, zz) in hexa(r, 0):
            pts.append((x, yy, Y + zz))
    m.convex(pts, mat)


@asset("apc", directions=32, mounts={"turret": TURRET}, variants={"fed": {"args": {"team": "fed"}}})
def apc_hull(team="alliance"):
    M = mats(team)
    m = Model("apc")
    with m.part("hull"):
        hull_section(m, M, -2.75, 2.5, 1.45, 1.45, M["shell"])
        hull_section(m, M, 2.5, 4.0, 1.45, 0.85, M["shell"])
    with m.part("bands"):
        hull_section(m, M, 1.06, 1.34, 1.48, 1.48, M["team"])
        hull_section(m, M, -1.74, -1.46, 1.48, 1.48, M["team"])
        hull_section(m, M, -2.85, -2.72, 1.4, 1.4, M["dark"])
    with m.part("rear"):
        m.box((0.1, 1.15, 0.95), M["mid"], pos=(-2.86, 0, Y))
        m.box((0.12, 1.25, 0.08), M["team_hazard"], pos=(-2.88, 0, Y + 0.52))
        m.box((0.06, 0.08, 0.5), M["gunmetal"], pos=(-2.93, -0.62, Y))
    with m.part("nose"):
        for yy in (-0.26, 0.26):
            m.box((0.06, 0.34, 0.16), M["glass"], pos=(4.0, yy, Y + 0.18), rotation=rot(pitch=-25))
        for yy in (-0.52, 0.52):
            m.box((0.06, 0.22, 0.1), M["light"], pos=(4.0, yy, Y - 0.2))
        m.box((0.2, 1.1, 0.14), M["dark"], pos=(3.95, 0, Y - 0.48))
    with m.mirrored("y"):
        with m.part("wheels"):
            for wx in (-1.9, 0.0, 1.9):
                m.prism(0.66, 0.5, M["rubber"], sides=22, axis="y", pos=(wx, 1.22, 0.66))
                m.prism(0.3, 0.06, M["hub"], sides=14, axis="y", pos=(wx, 1.49, 0.66), params=(0.3, 0, 0, 0))
                m.box((0.9, 0.5, 0.12), M["dark"], pos=(wx, 1.22, Y - 0.12))
        with m.part("rails"):
            m.box((4.6, 0.12, 0.12), M["mid"], pos=(-0.2, 1.3, Y + 0.42), rotation=rot(roll=-28))
        with m.part("ports"):
            for px in (-1.0, 0.4):
                m.box((0.28, 0.06, 0.14), M["gunmetal"], pos=(px, 1.43, Y + 0.12))
    with m.part("roof"):
        m.prism(0.42, 0.2, M["dark"], sides=6, axis="z", pos=(TURRET[0], 0, Y + 0.85))
        m.box((1.4, 0.9, 0.05), M["grate"], pos=(-1.7, 0, Y + 0.88))
        m.capsule((-1.4, -0.5, Y + 0.87), (-1.4, -0.5, Y + 1.4), 0.03, M["dark"])
        m.sphere(0.06, M["light"], pos=(-1.4, -0.5, Y + 1.42))
    m.mounts["turret"] = TURRET
    return m


@asset("apc_turret", directions=32, ground=False, variants={"fed": {"args": {"team": "fed"}}})
def apc_turret(team="alliance"):
    M = mats(team)
    m = Model("apc_turret")
    with m.part("turret"):
        m.prism(0.36, 0.3, M["shell"], sides=6, axis="z", pos=(0, 0, 0.15))
        m.box((0.6, 0.42, 0.3), M["shell"], pos=(0.05, 0, 0.25))
        m.box((0.61, 0.43, 0.06), M["team"], pos=(0.05, 0, 0.33))
        m.prism(0.05, 0.9, M["gunmetal"], sides=10, axis="x", pos=(0.75, 0, 0.24))
        m.prism(0.07, 0.12, M["gunmetal"], sides=10, axis="x", pos=(1.2, 0, 0.24))
        m.box((0.12, 0.08, 0.08), M["light"], pos=(0.2, 0.15, 0.42))
    return m
