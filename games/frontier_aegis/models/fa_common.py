"""Shared palettes and materials for Frontier Aegis.

Coordinates: x = forward, y = left, z = up, metres. The game's own scale
(infantry about 2.1 m tall, APC about 6 m long) is kept so sprites match hit radii.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from spritebaker import Mat  # noqa: E402

# Team palettes, taken from the game's PLAYER and FAC tables.
# W suit/armour white, C team colour, D dark, M mid grey, V visor, A accent light
PALETTES = {
    "alliance": dict(W="#eef1f4", C="#f2701c", D="#3a4450", M="#9aa6b2", V="#ffc65a", A="#46c8ff"),
    "fed": dict(W="#e8ecf5", C="#2f4fbf", D="#141a33", M="#4a5a8a", V="#ffd84a", A="#9fd0ff"),
    "cybrex": dict(W="#c4ccd4", C="#7a8591", D="#1c2026", M="#4a525c", V="#b6ff3b", A="#b6ff3b"),
    "old": dict(W="#d8dde2", C="#8a96a2", D="#2a3036", M="#5a6672", V="#ff3b3b", A="#ff3b3b"),
    "clone": dict(W="#d9d2c8", C="#c23a6a", D="#3a2a30", M="#7a6a70", V="#ff3b3b", A="#ff6ad5"),
}


def mats(team: str = "alliance") -> dict:
    p = PALETTES[team]
    return {
        "shell": Mat("metal_plates", [p["W"], "#d4d9de"], scale=1.2, params=(0.6, 0, 0, 0), spec=0.35, rough=0.4),
        "shell_plain": Mat("solid", [p["W"]], spec=0.35, rough=0.4),
        "team": Mat("solid", [p["C"]], spec=0.3, rough=0.45),
        "team_hazard": Mat("hazard", [p["C"], "#1d2228"], scale=0.35, spec=0.2),
        "dark": Mat("solid", [p["D"]], spec=0.25, rough=0.5),
        "mid": Mat("riveted", [p["M"], "#7c8792"], scale=0.6, spec=0.3, rough=0.5),
        "gunmetal": Mat("solid", ["#22272e"], spec=0.6, rough=0.3),
        "visor": Mat("glass", [p["V"], "#7a4a10"], spec=2.0, rough=0.05, wear=0.0),
        "glass": Mat("glass", ["#7fb6dd", "#1f3550"], spec=1.6, rough=0.05, wear=0.0),
        "light": Mat("solid", [p["A"]], spec=1.0, rough=0.1, wear=0.0),
        "fabric": Mat("canvas", ["#c9ced3"], scale=0.3, spec=0.05, rough=0.9, wear=0.2),
        "rubber": Mat("tyre", ["#1d1f22", "#2b2e33"], scale=0.5, spec=0.05, rough=0.9, wear=0.0),
        "hub": Mat("road_wheel", ["#2b2e33", p["M"]], spec=0.3, wear=0.4),
        "vents": Mat("vents", [p["M"]], scale=0.4),
        "grate": Mat("grate", ["#3a4048", "#0e1012"], scale=0.5, params=(0.3, 0, 0, 0)),
        "concrete": Mat("concrete", ["#b9b4a8", "#9c978c"], scale=1.5, spec=0.05, rough=0.9),
        "panel": Mat("windows", ["#2a3440", "#7fb6dd"], scale=0.6, spec=0.8),
        "solar": Mat("windows", ["#16244a", "#3d6fc0"], scale=0.5, spec=1.2, rough=0.15, wear=0.0),
        "crystal": Mat("solid", ["#5ef0ff"], spec=1.5, rough=0.1, wear=0.0),
        "track": Mat("track_links", ["#3a3f46", "#2a2e34", "#9aa3ad"], spec=0.35, rough=0.5),
    }
