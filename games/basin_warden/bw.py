"""Basin Warden bake helpers: render baked models into the game's own atlas layout.

The game (three.js) draws every unit as a camera-facing quad. Each sheet is a grid of
square cells: one column per direction, one row per animation frame. A cell is `span`
world units wide; the ground point sits at `ay` of the cell height from the bottom.
Direction column c faces ground angle c * 360/dirs, measured like the game's
Math.atan2(dx, dz): 0 = toward the camera (+z), 90 = +x (screen right).
"""
from __future__ import annotations

import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from spritebaker import Camera, Grade, Light, Mat, Model, Quality, Weather, native, post  # noqa: E402
from spritebaker.bake import _settings  # noqa: E402

ELEV = 57.0          # the game's chase camera sits at (0, 52, 33) from its focus


def dusk_light() -> Light:
    # scene sun at (-140, 120, 60): from screen left, slightly toward the camera, low
    return Light(sun_azimuth=203, sun_elevation=55, sun_color=(1.0, 0.80, 0.62), sun_intensity=2.5,
                 sky_color=(0.62, 0.52, 0.80), sky_intensity=0.85, bounce_color=(0.55, 0.38, 0.36),
                 bounce_intensity=0.4, shadow_opacity=0.45)


@dataclass
class Look:
    name: str
    weather: Weather
    grade: Grade
    quality: Quality = field(default_factory=lambda: Quality(supersample=4, shadow_rays=2, ao_rays=4))


LOOKS = {
    "gritty": Look("gritty", Weather(dirt=0.85, dirt_height=1.8, edge_wear=0.8, rain=0.6, burn=0.08, dirt_color="#4e4034"),
                   Grade(contrast=1.14, saturation=0.72, sharpen=0.6, depth_outline=0.5, gain=(1.0, 0.96, 0.9))),
    "clean": Look("clean", Weather(dirt=0.06, dirt_height=0.5, edge_wear=0.08, rain=0.0),
                  Grade(contrast=1.05, saturation=1.05, sharpen=0.35, depth_outline=0.3, edge_sharpen=0.9)),
}


def seg_R(a, b):
    """Rotation whose local x runs from a to b (y kept as close to world y as possible)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    u = b - a
    u /= np.linalg.norm(u)
    v = np.array([0.0, 1.0, 0.0])
    if abs(u @ v) > 0.95:
        v = np.array([0.0, 0.0, 1.0])
    w = np.cross(u, v); w /= np.linalg.norm(w)
    v = np.cross(w, u)
    return np.column_stack([u, v, w])


def seg_box(m: Model, a, b, wy, hz, mat, flags=0, extend=0.0):
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = np.linalg.norm(b - a) + 2 * extend
    return m.box((L, wy, hz), mat, pos=(a + b) / 2, rotation=seg_R(a, b), flags=flags)


def ik2(hip, foot, l1, l2, bend=1.0):
    """Two-bone IK in the x-z plane. bend=+1 puts the knee forward (+x)."""
    hip, foot = np.asarray(hip, float), np.asarray(foot, float)
    d = foot - hip
    L = min(np.linalg.norm(d), l1 + l2 - 1e-3)
    dirv = d / np.linalg.norm(d)
    a = (l1 * l1 - l2 * l2 + L * L) / (2 * L)
    h = math.sqrt(max(l1 * l1 - a * a, 0))
    perp = np.array([dirv[2], 0.0, -dirv[0]]) * bend   # rotate in x-z plane
    if perp[0] * bend < 0:
        perp = -perp
    return hip + dirv * a + perp * h


# ----------------------------------------------------------------- rendering

def _job(args):
    shapes, planes, s = args
    native.lib()
    return native.render(shapes, planes, s)


def game_heading(ang_deg: float) -> float:
    """Game ground angle (atan2(dx, dz)) -> baker heading (0 = screen right, clockwise)."""
    return (90.0 - ang_deg) % 360.0


def render_cells(models, cell, span, ay, angles, look: Look, light=None, ground=True, procs=None, scale=1, zoom=1.0,
                 fit=True):
    """models: list (frames). angles: list of game angles (degrees).
    Renders at ppm = cell*scale/span*zoom. With fit, the cell grows (never shrinks below
    cell*scale) until nothing is clipped, keeping ppm fixed.
    Returns (cells[frame][dir] RGBA uint8, cell_px, span_world, ay)."""
    light = light or dusk_light()
    px = int(round(cell * scale))
    ppm = px / span * zoom
    cam = Camera(ppm=ppm, elevation=ELEV)
    procs = procs or os.cpu_count() or 1
    packed = [m.pack()[:2] for m in models]
    if fit:   # cheap probe at low quality on a big canvas to find the extent
        W = H = 4 * px
        probe = Quality(supersample=1, shadow_rays=1, ao_rays=0)
        pick = sorted(set([0, len(models) // 2]))
        jobs = [(packed[k][0], packed[k][1], _settings(W, H, game_heading(a), models[k], cam, light, look.weather, probe, ground, 7))
                for k in pick for a in angles]
        with ProcessPoolExecutor(procs) as ex:
            res = list(ex.map(_job, jobs, chunksize=2))
        cx = cy = W // 2
        dx = up = down = 0
        for rgba, *_ in res:
            ys, xs = np.nonzero(rgba[..., 3] > 0.025)
            if len(xs):
                dx = max(dx, cx - xs.min(), xs.max() + 1 - cx)
                up = max(up, cy - ys.min())
                down = max(down, ys.max() + 1 - cy)
        dx, up, down = dx + 3, up + 3, down + 3
        size = int(math.ceil(max(px, 2 * dx, up + down) / 4) * 4)
        d = max(down, int(round(ay * size)))
        if up + d > size:
            size = int(math.ceil((up + d) / 4) * 4)
        W, H = size, 2 * max(d, size - d)
    else:
        size, d = px, int(round(ay * px))
        W, H = px, 2 * px
    jobs = [(packed[k][0], packed[k][1], _settings(W, H, game_heading(a), m, cam, light, look.weather, look.quality, ground, 7))
            for k, m in enumerate(models) for a in angles]
    with ProcessPoolExecutor(procs) as ex:
        res = list(ex.map(_job, jobs, chunksize=2))
    imgs = [post.process(rgba, depth, look.grade) for (rgba, depth, _p, _n) in res]
    cy = H // 2
    top = cy + d - size
    left = (W - size) // 2
    out = [im[top:top + size, left:left + size] for im in imgs]
    n = len(angles)
    return [out[k * n:(k + 1) * n] for k in range(len(models))], size, size / ppm, d / size


def sheet(cells, cols_are_dirs=True):
    """cells[frame][dir] -> image with a column per dir and a row per frame."""
    rows, cols = len(cells), len(cells[0])
    h, w = cells[0][0].shape[:2]
    img = np.zeros((rows * h, cols * w, 4), np.uint8)
    for r in range(rows):
        for c in range(cols):
            img[r * h:(r + 1) * h, c * w:(c + 1) * w] = cells[r][c]
    return img


def save(img, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(img).save(path, optimize=True)
