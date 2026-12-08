"""Command hub: hexagonal plinth, drum, dome, comms mast, solar wings."""
from __future__ import annotations

import math

from fa_common import mats
import fa_auto

fa_auto.HAND.update({'hub'})
from spritebaker import Model, asset, rot

S = 1.8   # the game scales the hub by 1.8


def hexprism(m, r, h, mat, z0, sides=6, x=0, y=0):
    m.prism(r, h, mat, sides=sides, axis="z", pos=(x, y, z0 + h / 2))


@asset("hub", directions=8, variants={"fed": {"args": {"team": "fed"}}})
def hub(team="alliance"):
    M = mats(team)
    m = Model("hub")
    with m.at((0, 0, 0)):
        with m.part("plinth"):
            m.frustum(7.0 * S, 6.6 * S, 1.6 * S, M["concrete"], sides=6, pos=(0, 0, 0.8 * S))
            for k in range(6):
                a = k * math.tau / 6
                m.box((0.4 * S, 2.2 * S, 0.12 * S), M["team_hazard"],
                      pos=(math.cos(a) * 6.55 * S, math.sin(a) * 6.55 * S, 1.62 * S), rotation=rot(yaw=math.degrees(a)))
        with m.part("drum"):
            m.frustum(5.4 * S, 5.0 * S, 2.6 * S, M["shell"], sides=6, pos=(0, 0, 2.9 * S))
            m.prism(5.1 * S, 0.45 * S, M["team"], sides=6, axis="z", pos=(0, 0, 3.7 * S))
            for k in range(6):
                a = k * math.tau / 6 + math.pi / 6
                m.box((0.12, 2.4 * S, 0.5 * S), M["panel"],
                      pos=(math.cos(a) * 4.6 * S, math.sin(a) * 4.6 * S, 2.6 * S), rotation=rot(yaw=math.degrees(a)))
        with m.part("dome"):
            m.ellipsoid((4 * S, 4 * S, 3.6 * S), M["shell_plain"], pos=(0, 0, 4.2 * S))
            m.prism(4.05 * S, 0.22 * S, M["light"], sides=36, axis="z", pos=(0, 0, 4.4 * S))
            m.prism(1.4 * S, 0.5 * S, M["team"], sides=24, axis="z", pos=(0, 0, 7.75 * S))
            m.prism(1.0 * S, 0.3 * S, M["glass"], sides=24, axis="z", pos=(0, 0, 8.1 * S))
        with m.part("door"):
            m.box((0.8 * S, 2.6 * S, 2.4 * S), M["mid"], pos=(4.6 * S, 0, 2.8 * S))
            m.box((0.82 * S, 2.2 * S, 0.2 * S), M["visor"], pos=(4.6 * S, 0, 4.0 * S))
            m.box((0.1, 1.6 * S, 1.9 * S), M["dark"], pos=(5.02 * S, 0, 2.55 * S))
        with m.part("mast"):
            m.prism(0.14 * S, 6 * S, M["dark"], sides=8, axis="z", pos=(-1.8 * S, -3.2 * S, 6 * S))
            m.frustum(1.2 * S, 0.2 * S, 0.4 * S, M["mid"], sides=16, pos=(-1.8 * S, -3.2 * S, 9 * S),
                      rotation=rot(pitch=25))
            m.sphere(0.12 * S, M["light"], pos=(-1.8 * S, -3.2 * S, 9.3 * S))
        with m.mirrored("y"):
            with m.part("solar"):
                m.box((0.2 * S, 0.2 * S, 2.2 * S), M["dark"], pos=(-2 * S, 7.4 * S, 1.1 * S))
                m.box((2 * S, 3.4 * S, 0.12 * S), M["solar"], pos=(-2 * S, 7.4 * S, 2.3 * S), rotation=rot(roll=-22))
        with m.part("pad"):
            m.prism(2.2 * S, 0.3 * S, M["dark"], sides=10, axis="z", pos=(-5.8 * S, 0, 1.75 * S))
            m.prism(1.6 * S, 0.32 * S, M["team_hazard"], sides=10, axis="z", pos=(-5.8 * S, 0, 1.76 * S))
    return m
