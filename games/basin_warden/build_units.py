"""Bake every Basin Warden unit/prop sheet in the game's atlas layout.
python build_units.py OUT_DIR [look] [names...]"""
import json, math, sys, time
from pathlib import Path
import numpy as np
import bw, units

S = 2  # resolution multiplier over the original sheets

# name: (builder(look, frame_arg), frame args, dirs, cell, span, ay, zoom, ground, scale)
SPEC = {
    "walker_legs":  (units.walker_legs, [i / 6 * math.tau for i in range(6)], 16, 128, 12.5, .16, 1.45, True, S),
    "walker_torso": (units.walker_torso, [False, True], 16, 128, 12.5, .16, 1.45, False, S),
    "tank_hull":    (units.tank_hull, [0, 1], 16, 128, 13, .28, 1.25, True, S),
    "tank_turret":  (units.tank_turret, [False, True], 16, 128, 13, .28, 1.25, False, S),
    "runner":       (units.runner, [0, 1], 16, 88, 11, .30, 1.7, True, S),
    "drone":        (units.drone, [0, 1, 2, 3], 8, 64, 8, .45, 1.3, False, S),
    "brute":        (units.brute, [0, 1], 16, 120, 15, .28, 1.3, True, S),
    "turret":       (lambda L, f: units.turret(L), [0], 16, 88, 11, .25, 1.3, True, S),
    "boss":         (units.boss, [i / 4 * math.tau for i in range(4)], 16, 256, 38, .16, 1.1, True, 1.5),
    "relay":        (units.relay, list(range(8)), 1, 224, 36, .12, 1.0, True, S),
    "cache":        (units.cache, [0, 1, 2, 3], 1, 40, 5, .25, 1.2, True, S),
    "cash":         (units.cash, list(range(8)), 1, 28, 3.4, .20, 1.6, True, S),
    "fix":          (units.fix, list(range(8)), 1, 28, 3.4, .20, 1.6, True, S),
    "traffic":      (units.traffic, [0, 1, 2], 16, 80, 10, .45, 1.1, False, S),
    "palm":         (lambda L, f: units.palm(L), [0], 1, 96, 16, .08, 1.0, True, S),
    "lamp":         (lambda L, f: units.lamp(L), [0], 1, 72, 12, .06, 1.0, True, S),
}


def build(out, look="gritty", names=None):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    atlas = {}
    for name, (fn, args, dirs, cell, span, ay, zoom, ground, sc) in SPEC.items():
        if names and name not in names:
            continue
        t = time.time()
        models = [fn(look, a) for a in args]
        angles = [i * 360 / dirs for i in range(dirs)]
        cells, px, span, ay = bw.render_cells(models, cell, span, ay, angles, bw.LOOKS[look], ground=ground, scale=sc, zoom=zoom)
        # rendering uses ppm = cell*scale/span*zoom
        img = bw.sheet(cells)
        bw.save(img, out / f"{name}.png")
        atlas[name] = {"file": f"{name}.png", "span": round(span, 3), "cell": px, "ay": round(ay, 4), "dirs": dirs, "frames": len(args)}
        print(f"{name}: {img.shape[1]}x{img.shape[0]} cell {px} span {span:.1f} ay {ay:.2f} in {time.time() - t:.1f}s", flush=True)
    return atlas


if __name__ == "__main__":
    out = sys.argv[1]
    look = sys.argv[2] if len(sys.argv) > 2 else "gritty"
    names = sys.argv[3:] or None
    a = build(out, look, names)
    p = Path(out) / "units_atlas.json"
    old = json.loads(p.read_text()) if p.exists() else {}
    old.update(a)
    p.write_text(json.dumps(old, indent=1))
