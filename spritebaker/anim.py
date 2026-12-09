"""Animated characters: one posed model per frame, baked in every direction.

    sheets = bake_character("elf_archer", build, {
        "idle": Anim([pose0, pose1, ...], fps=8, loop=True),
        "walk": Anim(walk_poses, fps=12, loop=True),
    }, out_dir, directions=8, cam=Camera(ppm=36))

writes one colour sheet per animation, `<name>_<anim>.png`, with one row per
direction (row i faces i * 360/directions degrees, 0 = screen right,
clockwise, as in `bake()`) and one column per frame, plus `<name>.json`
describing every animation. All sheets of a character share one frame size
and anchor, so switching animation never makes the sprite jump.
"""
from __future__ import annotations

import json
import math
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image

from . import native, post
from .bake import Camera, Light, Quality, Weather, _settings, frame_size, project, yaw_for_screen_angle
from .model import Model


@dataclass
class Anim:
    poses: list
    fps: float = 10.0
    loop: bool = True
    events: dict = field(default_factory=dict)   # e.g. {"release": 5}: frame indices the game cares about


def _render(job):
    shapes, planes, settings = job
    native.lib()
    return native.render(shapes, planes, settings)


def bake_character(name: str, build: Callable[..., Model], anims: dict, out_dir, directions: int = 8,
                   cam: Camera | None = None, light: Light | None = None, weather: Weather | None = None,
                   quality: Quality | None = None, grade: post.Grade | None = None,
                   anchor=(0.0, 0.0, 0.8), size: tuple | None = None, procs: int | None = None,
                   seed: int = 7, crop: bool = True, pad: int = 1, log=print) -> dict:
    cam, light = cam or Camera(), light or Light()
    weather = weather or Weather(dirt=0.0, edge_wear=0.0, rain=0.0)
    quality, grade = quality or Quality(), grade or post.Grade()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    anchor = np.asarray(anchor, float)

    models = {}
    for an, a in anims.items():
        models[an] = []
        for pose in a.poses:
            m = build(pose)
            m.anchor = anchor.copy()
            models[an].append(m)
    if size is None:
        w = h = 0
        for ms in models.values():
            for m in ms:
                fw, fh = frame_size(m, cam, light, True)
                w, h = max(w, fw), max(h, fh)
        size = (w, h)
    w, h = size

    # with cam.screen_facing, row i shows the character facing i*360/N degrees on screen
    headings = [i * 360.0 / directions for i in range(directions)]
    if getattr(cam, "screen_facing", False):
        headings = [yaw_for_screen_angle(hd, cam.elevation) for hd in headings]
    jobs, keys = [], []
    for an, ms in models.items():
        for fi, m in enumerate(ms):
            shapes, planes, _ = m.pack()
            for di, hd in enumerate(headings):
                jobs.append((shapes, planes, _settings(w, h, hd, m, cam, light, weather, quality, True, seed)))
                keys.append((an, fi, di))
    log(f"  {name}: {len(jobs)} frames at {w}x{h}")
    procs = procs or os.cpu_count() or 1
    if procs > 1:
        with ProcessPoolExecutor(procs) as ex:
            results = list(ex.map(_render, jobs, chunksize=4))
    else:
        results = [_render(j) for j in jobs]

    frames = [post.process(rgba, depth, grade) for (rgba, depth, _p, _n) in results]
    # crop every frame to the union of what any frame covers, so the anchor stays put
    x0, y0, x1, y1 = w, h, 0, 0
    for f in frames:
        ys, xs = np.nonzero(f[..., 3] > 3)
        if len(xs):
            x0, y0, x1, y1 = min(x0, xs.min()), min(y0, ys.min()), max(x1, xs.max() + 1), max(y1, ys.max() + 1)
    if crop and x1 > x0:
        x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
        x1, y1 = min(w, x1 + pad), min(h, y1 + pad)
    else:
        x0, y0, x1, y1 = 0, 0, w, h
    cx, cy = w / 2 - x0, h / 2 - y0
    w, h = int(x1 - x0), int(y1 - y0)
    sheets = {an: np.zeros((directions * h, len(a.poses) * w, 4), np.uint8) for an, a in anims.items()}
    for (an, fi, di), f in zip(keys, frames):
        sheets[an][di * h:(di + 1) * h, fi * w:(fi + 1) * w] = f[y0:y0 + h, x0:x0 + w]

    meta = {
        "name": name,
        "frame_size": [w, h],
        "directions": directions,
        "heading": "row i faces i*360/directions deg; 0 = screen right, clockwise (Godot Vector2.angle)",
        "anchor_px": [cx, cy],
        "feet_px": [cx + project((0, 0, 0), 0.0, anchor, cam)[0], cy + project((0, 0, 0), 0.0, anchor, cam)[1]],
        "ppm": cam.ppm,
        "elevation": cam.elevation,
        "animations": {},
    }
    for an, a in anims.items():
        f = f"{name}_{an}.png"
        Image.fromarray(sheets[an]).save(out / f, optimize=True)
        meta["animations"][an] = {"sheet": f, "frames": len(a.poses), "fps": a.fps, "loop": a.loop,
                                  "events": a.events}
    (out / f"{name}.json").write_text(json.dumps(meta, indent=1))
    return meta
