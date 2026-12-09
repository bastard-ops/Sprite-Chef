"""Hand-built Alliance buildings: habitat barracks and vehicle bay.

Footprints follow the game's models at its 1.8x building scale. x forward (the door side),
y left, z up.
"""
from __future__ import annotations

import math

import fa_auto
from fa_common import mats
from spritebaker import Mat, Model, asset, rot

fa_auto.HAND.update({"barracks", "factory"})
S = 1.8


def quonset(m, M, x, length, r, z0, mat, ribs=True):
    """Half-cylinder hall lying along y, centred at x, base at z0."""
    m.extrude([(r * math.cos(a), r * math.sin(a)) for a in [i * math.pi / 14 for i in range(15)]],
              length, mat, pos=(x, 0, z0))
    if ribs:
        for k in range(7):
            yy = -length / 2 + 0.15 + k * (length - 0.3) / 6
            m.extrude([((r + 0.06) * math.cos(a), (r + 0.06) * math.sin(a)) for a in [i * math.pi / 14 for i in range(15)]],
                      0.12, M["dark"], pos=(x, yy, z0))


@asset("barracks", directions=8)
def barracks(team="alliance"):
    M = mats(team)
    hull = Mat("corrugated", ["#e9edf1", "#c9d0d6"], scale=0.35, spec=0.35, rough=0.45)
    m = Model("barracks")
    with m.part("base"):
        m.box((6.6 * S, 9.4 * S, 0.5 * S), M["concrete"], pos=(0, 0, 0.25 * S))
        m.box((6.4 * S, 9.0 * S, 0.9 * S), M["mid"], pos=(0, 0, 0.9 * S))
        m.box((6.42 * S, 9.02 * S, 0.12 * S), M["team"], pos=(0, 0, 1.3 * S))
    with m.part("halls"):
        for x in (-1.6 * S, 1.6 * S):
            quonset(m, M, x, 9.0 * S, 2.5 * S, 1.2 * S, hull)
            for yy in (-4.55 * S, 4.55 * S):
                m.box((0.1, 0.25 * S, 1.2 * S), M["glass"], pos=(x, yy, 2.2 * S))
        m.box((0.5 * S, 9.0 * S, 0.6 * S), M["dark"], pos=(0, 0, 3.4 * S))   # valley gutter
    with m.part("windows"):
        for x in (-1.6 * S, 1.6 * S):
            for k in range(6):
                yy = -3.6 * S + k * 1.44 * S
                side = 1 if x > 0 else -1
                ang = math.radians(38)
                m.box((0.5 * S, 0.6 * S, 0.06), M["glass"],
                      pos=(x + side * 2.05 * S, yy, 1.2 * S + 1.45 * S), rotation=rot(pitch=-side * 52))
    with m.part("airlock"):
        m.box((1.6 * S, 2.4 * S, 2.4 * S), M["shell"], pos=(3.9 * S, 0, 1.2 * S + 1.2 * S - 1.2 * S + 1.2 * S))
        m.box((0.1, 1.5 * S, 1.8 * S), M["dark"], pos=(4.72 * S, 0, 2.1 * S))
        m.box((0.12, 1.7 * S, 0.14 * S), M["team_hazard"], pos=(4.74 * S, 0, 3.1 * S))
        m.box((1.62 * S, 2.42 * S, 0.18 * S), M["team"], pos=(3.9 * S, 0, 3.55 * S))
        for yy in (-0.95 * S, 0.95 * S):
            m.box((0.08, 0.12 * S, 0.12 * S), M["light"], pos=(4.74 * S, yy, 3.2 * S))
        m.box((1.2 * S, 3.0 * S, 0.1 * S), M["grate"], pos=(5.2 * S, 0, 1.25 * S))   # step plate
    with m.part("roof"):
        m.ellipsoid((1.4 * S, 1.4 * S, 1.2 * S), M["visor"], pos=(0, 3.4 * S, 3.6 * S))
        m.prism(1.45 * S, 0.2 * S, M["mid"], sides=24, axis="z", pos=(0, 3.4 * S, 3.6 * S))
        m.capsule((-1.6 * S, -3.6 * S, 3.6 * S), (-1.6 * S, -3.6 * S, 6.0 * S), 0.07 * S, M["dark"])
        m.sphere(0.12 * S, M["light"], pos=(-1.6 * S, -3.6 * S, 6.05 * S))
        for k in range(3):
            m.box((0.8 * S, 0.8 * S, 0.5 * S), M["vents"], pos=(1.6 * S, -2.5 * S + k * 1.1 * S, 3.75 * S))
    with m.mirrored("y"):
        with m.part("tanks"):
            m.prism(0.35 * S, 2.2 * S, M["team"], sides=14, axis="x", pos=(-3.6 * S, 4.4 * S, 0.9 * S))
    return m


@asset("factory", directions=8)
def factory(team="alliance"):
    M = mats(team)
    hull = Mat("corrugated", ["#e9edf1", "#c9d0d6"], scale=0.45, spec=0.35, rough=0.45)
    m = Model("factory")
    with m.part("base"):
        m.box((10.8 * S, 9.0 * S, 0.4 * S), M["concrete"], pos=(0, 0, 0.2 * S))
        m.box((10.4 * S, 8.6 * S, 0.8 * S), M["mid"], pos=(0, 0, 0.6 * S))
    with m.part("hangar"):
        # a big vaulted hangar lying along x (door at +x)
        prof = [(4.0 * S * math.cos(a), 4.0 * S * math.sin(a)) for a in [i * math.pi / 16 for i in range(17)]]
        m.extrude(prof, 10 * S, hull, pos=(0, 0, 0.8 * S), axis="x")
        for k in range(6):
            xx = -4.8 * S + k * 1.9 * S
            m.extrude([(4.08 * S * math.cos(a), 4.08 * S * math.sin(a)) for a in [i * math.pi / 16 for i in range(17)]],
                      0.18 * S, M["dark"], pos=(xx, 0, 0.8 * S), axis="x")
        m.extrude([(4.1 * S * math.cos(a), 4.1 * S * math.sin(a)) for a in [i * math.pi / 16 for i in range(17)]],
                  0.3 * S, M["team"], pos=(4.95 * S, 0, 0.8 * S), axis="x")
    with m.part("door"):
        m.box((0.2, 4.4 * S, 3.0 * S), M["dark"], pos=(5.1 * S, 0, 2.3 * S))
        for k in range(6):
            m.box((0.22, 4.3 * S, 0.06 * S), M["mid"], pos=(5.11 * S, 0, 1.0 * S + k * 0.5 * S))
        m.box((0.25, 4.6 * S, 0.25 * S), M["team_hazard"], pos=(5.12 * S, 0, 3.9 * S))
        m.box((1.6 * S, 4.6 * S, 0.06 * S), M["team_hazard"], pos=(5.9 * S, 0, 0.42 * S))
        for yy in (-2.5 * S, 2.5 * S):
            m.box((0.12, 0.18 * S, 0.18 * S), M["light"], pos=(5.14 * S, yy, 4.1 * S))
    with m.part("crane"):
        m.box((0.4 * S, 0.4 * S, 7 * S), M["team"], pos=(0, -2.2 * S, 5.0 * S), rotation=rot(yaw=0, pitch=90 - 23, roll=0))
        m.box((0.3 * S, 0.3 * S, 4.5 * S), M["dark"], pos=(-2.0 * S, -3.6 * S, 2.7 * S))
    with m.part("stack"):
        m.prism(0.6 * S, 3.0 * S, M["dark"], sides=14, axis="z", pos=(-3.6 * S, 3.4 * S, 4.4 * S))
        m.prism(0.65 * S, 0.3 * S, M["team"], sides=14, axis="z", pos=(-3.6 * S, 3.4 * S, 5.5 * S))
    with m.part("annex"):
        m.box((1.6 * S, 1.6 * S, 1.0 * S), M["shell"], pos=(3.6 * S, 3.6 * S, 1.3 * S))
        m.box((1.62 * S, 1.62 * S, 0.12 * S), M["team"], pos=(3.6 * S, 3.6 * S, 1.75 * S))
        m.box((0.06, 0.9 * S, 0.4 * S), M["glass"], pos=(4.42 * S, 3.6 * S, 1.4 * S))
    return m
