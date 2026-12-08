"""Composite baked sheets the way the Godot side draws them, for a quick look.

python examples/preview.py out/tank preview.png
"""
import json
import math
import sys
from pathlib import Path

from PIL import Image


def load(d, name):
    meta = json.loads((Path(d) / f"{name}.json").read_text())
    return meta, Image.open(Path(d) / f"{name}.png").convert("RGBA")


def frame(meta, sheet, angle_deg):
    n = meta["directions"]
    i = round(angle_deg / (360 / n)) % n
    w, h = meta["frame_size"]
    r, c = divmod(i, meta["columns"])
    return i, sheet.crop((c * w, r * h, (c + 1) * w, (r + 1) * h))


def draw_unit(canvas, d, hull, turret, pos, hull_angle, turret_angle):
    hm, hs = load(d, hull)
    i, hf = frame(hm, hs, hull_angle)
    ax, ay = hm["anchor_px"]
    canvas.alpha_composite(hf, (int(pos[0] - ax), int(pos[1] - ay)))
    if turret:
        tm, ts = load(d, turret)
        _, tf = frame(tm, ts, turret_angle)
        dx, dy = hm["mounts"]["turret"][i]
        tx, ty = tm["anchor_px"]
        canvas.alpha_composite(tf, (int(round(pos[0] + dx - tx)), int(round(pos[1] + dy - ty))))


def main(d, out):
    W, H = 1100, 560
    canvas = Image.new("RGBA", (W, H), (112, 122, 84, 255))
    for k in range(8):
        a = k * 45
        draw_unit(canvas, d, "tank_hull", "tank_turret", (90 + k * 130, 90), a, a)
        draw_unit(canvas, d, "tank_hull", "tank_turret", (90 + k * 130, 230), a, a + 60)
        draw_unit(canvas, d, "tank_hull_winter", "tank_turret_winter", (90 + k * 130, 370), a, a - 30)
    for k, kind in enumerate(("burnt", "blown", "tracks_off")):
        draw_unit(canvas, d, f"tank_wreck_{kind}", None, (150 + k * 300, 490), 30 + k * 60, 0)
    canvas.resize((W * 2, H * 2), Image.NEAREST).save(out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
