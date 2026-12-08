"""Alliance light infantry trooper: colonist spacesuit, backpack, rifle."""
from __future__ import annotations

from fa_common import mats
import fa_auto

fa_auto.HAND.update({'inf'})
from spritebaker import Model, asset, rot


def trooper(m: Model, M: dict, rifle=True):
    # legs (slightly apart, knee pads), boots
    with m.mirrored("y"):
        with m.part("legs"):
            m.capsule((0.0, 0.16, 0.18), (0.02, 0.17, 0.62), 0.13, M["shell_plain"])
            m.capsule((0.02, 0.17, 0.62), (0.0, 0.16, 0.98), 0.145, M["shell_plain"])
            m.ellipsoid((0.11, 0.1, 0.1), M["team"], pos=(0.1, 0.17, 0.6))
            m.box((0.34, 0.2, 0.14), M["dark"], pos=(0.05, 0.16, 0.07))
        with m.part("arms"):
            m.ellipsoid((0.16, 0.14, 0.14), M["shell_plain"], pos=(0.0, 0.33, 1.47))
            m.capsule((0.02, 0.34, 1.42), (0.18, 0.3, 1.16), 0.1, M["shell_plain"])
            m.capsule((0.18, 0.3, 1.16), (0.42, 0.12, 1.2), 0.09, M["shell_plain"])
            m.sphere(0.08, M["dark"], pos=(0.44, 0.1, 1.2))
    with m.part("torso"):
        m.ellipsoid((0.24, 0.29, 0.22), M["shell"], pos=(0.0, 0, 1.06))
        m.box((0.36, 0.5, 0.42), M["shell"], pos=(0.0, 0, 1.3))
        m.box((0.38, 0.52, 0.08), M["team"], pos=(0.0, 0, 1.08))
        m.box((0.06, 0.26, 0.2), M["mid"], pos=(0.2, 0, 1.32))
        m.box((0.04, 0.05, 0.05), M["light"], pos=(0.23, -0.08, 1.38))
        m.box((0.04, 0.05, 0.05), M["team"], pos=(0.23, 0.0, 1.38))
    with m.part("pack"):
        m.box((0.3, 0.46, 0.56), M["mid"], pos=(-0.32, 0, 1.3))
        m.box((0.31, 0.47, 0.06), M["team"], pos=(-0.32, 0, 1.5))
        m.prism(0.07, 0.42, M["dark"], sides=10, axis="z", pos=(-0.47, 0.13, 1.26))
        m.prism(0.07, 0.42, M["dark"], sides=10, axis="z", pos=(-0.47, -0.13, 1.26))
        m.capsule((-0.36, 0.17, 1.58), (-0.36, 0.17, 1.95), 0.012, M["dark"])
        m.sphere(0.025, M["light"], pos=(-0.36, 0.17, 1.96))
    with m.part("helmet"):
        m.box((0.18, 0.36, 0.08), M["dark"], pos=(0.0, 0, 1.55))
        m.sphere(0.25, M["shell_plain"], pos=(0.02, 0, 1.78))
        m.ellipsoid((0.17, 0.2, 0.13), M["visor"], pos=(0.12, 0, 1.79))
        m.box((0.06, 0.06, 0.12), M["team"], pos=(-0.02, 0.24, 1.78))
        m.box((0.04, 0.04, 0.04), M["light"], pos=(0.12, 0.24, 1.82))
    if rifle:
        with m.part("rifle"):
            with m.at((0.48, 0.1, 1.24), rot(pitch=-4)):
                m.box((0.72, 0.07, 0.1), M["gunmetal"], pos=(0.12, 0, 0))
                m.box((0.16, 0.06, 0.16), M["gunmetal"], pos=(-0.06, 0, -0.1))
                m.box((0.24, 0.08, 0.08), M["team"], pos=(0.08, 0, 0.07))
                m.prism(0.022, 0.3, M["gunmetal"], sides=8, axis="x", pos=(0.6, 0, 0.01))
                m.box((0.04, 0.03, 0.03), M["light"], pos=(0.4, 0, 0.07))


@asset("inf", directions=32, variants={"fed": {"args": {"team": "fed"}}})
def light_infantry(team="alliance"):
    M = mats(team)
    m = Model("inf")
    trooper(m, M)
    return m
