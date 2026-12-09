"""Bake a model into direction sheets: colour, model-position, normal, plus JSON metadata.

Heading convention (matches Godot 2D): frame i shows the unit facing
i * 360/N degrees, where 0 = facing screen right and angles increase clockwise
on screen (Vector2.angle()). Frame = posmod(round(angle / (TAU / N)), N).
"""
from __future__ import annotations

import json
import math
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from . import native, post
from .model import Model, color


@dataclass
class Weather:
    """Per-render weathering, evaluated in the tracer at each hit point."""
    dirt: float = 0.5
    dirt_height: float = 0.7       # metres above ground where dirt fades out
    edge_wear: float = 0.35
    snow: float = 0.0
    burn: float = 0.0
    rain: float = 0.25
    wet: float = 0.0
    dirt_color: str = "#6b5a43"
    snow_color: str = "#eef2f6"


@dataclass
class Light:
    sun_azimuth: float = 150.0     # degrees, screen-relative: 0 = from screen right, 90 = from screen top
    sun_elevation: float = 48.0
    sun_color: tuple = (1.0, 0.95, 0.86)
    sun_intensity: float = 2.3
    sky_color: tuple = (0.55, 0.65, 0.85)
    sky_intensity: float = 0.75
    bounce_color: tuple = (0.55, 0.48, 0.38)
    bounce_intensity: float = 0.35
    sun_softness: float = 0.06     # radius of the jittered sun disc (radians-ish)
    shadow_opacity: float = 0.6


@dataclass
class Quality:
    supersample: int = 4           # ss x ss samples per pixel
    shadow_rays: int = 2           # per sample
    ao_rays: int = 3               # per sample
    ao_distance: float = 0.9


@dataclass
class Camera:
    ppm: float = 12.0              # pixels per metre, shared across a project
    elevation: float = 38.0        # degrees above horizontal
    margin_px: int = 2
    # False: frame i turns the model i*360/N degrees about its vertical axis (even steps in the
    # ground plane). True: frame i points the model's nose i*360/N degrees on screen, which is
    # what a game that picks a frame from a unit's on-screen heading (e.g. 2:1 isometric) wants.
    screen_facing: bool = False


def yaw_for_screen_angle(angle_deg: float, elev_deg: float) -> float:
    """Ground-plane yaw (degrees) whose nose shows at `angle_deg` on screen at this camera elevation."""
    a, e = math.radians(angle_deg), math.radians(elev_deg)
    return math.degrees(math.atan2(math.sin(a) / max(math.sin(e), 1e-6), math.cos(a))) % 360.0


def _cam_vectors(elev_deg: float, heading_deg: float):
    e = math.radians(elev_deg)
    fwd = np.array([0, math.cos(e), -math.sin(e)])
    right = np.array([1.0, 0, 0])
    up = np.array([0, math.sin(e), math.cos(e)])
    th = math.radians(heading_deg)
    Rz = np.array([[math.cos(th), -math.sin(th), 0], [math.sin(th), math.cos(th), 0], [0, 0, 1]])
    return Rz @ fwd, Rz @ right, Rz @ up, Rz


def _sun_world(light: Light):
    """Sun direction in the un-rotated camera frame (camera looks north)."""
    az, el = math.radians(light.sun_azimuth), math.radians(light.sun_elevation)
    return np.array([math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)])


def frame_size(model: Model, cam: Camera, light: Light, ground: bool):
    lo, hi = model.bounds()
    a = model.anchor
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]) - a
    rxy = np.sqrt(corners[:, 0] ** 2 + corners[:, 1] ** 2).max()
    zmax, zmin = corners[:, 2].max(), corners[:, 2].min()
    e = math.radians(cam.elevation)
    shadow = (hi[2] - 0) / math.tan(math.radians(light.sun_elevation)) * 0.8 if ground else 0.0
    half_w = rxy + shadow
    half_h = max(rxy * math.sin(e) + zmax * math.cos(e), rxy * math.sin(e) - zmin * math.cos(e)) + shadow * math.sin(e)
    w = 2 * math.ceil(half_w * cam.ppm + cam.margin_px)
    h = 2 * math.ceil(half_h * cam.ppm + cam.margin_px)
    return w, h


def _settings(w, h, heading, model: Model, cam: Camera, light: Light, weather: Weather, q: Quality, ground: bool, seed: int):
    fwd, right, up, Rz = _cam_vectors(cam.elevation, heading)
    s = np.zeros(1, native.RENDER_DTYPE)[0]
    s["width"], s["height"], s["ss"] = w, h, q.supersample
    s["shadow_rays"], s["ao_rays"], s["seed"], s["use_ground"] = q.shadow_rays, q.ao_rays, seed, int(ground)
    s["origin"] = model.anchor - fwd * 60.0
    s["fwd"], s["right"], s["up"] = fwd, right * (w / cam.ppm), up * (h / cam.ppm)
    s["sun_dir"] = Rz @ _sun_world(light)
    s["sun_color"] = np.array(light.sun_color) * light.sun_intensity
    s["sky_color"] = np.array(light.sky_color) * light.sky_intensity
    s["bounce_color"] = np.array(light.bounce_color) * light.bounce_intensity
    s["sun_radius"], s["ao_dist"], s["ground_z"], s["shadow_opacity"] = light.sun_softness, q.ao_distance, 0.0, light.shadow_opacity
    s["dirt"], s["dirt_height"], s["edge_wear"], s["snow"] = weather.dirt, weather.dirt_height, weather.edge_wear, weather.snow
    s["burn"], s["rain"], s["wet"] = weather.burn, weather.rain, weather.wet
    s["dirt_color"], s["snow_color"] = color(weather.dirt_color), color(weather.snow_color)
    return s


def project(point, heading: float, anchor, cam: Camera):
    """Pixel offset (dx, dy) of a model point from the anchor at a given heading."""
    _, right, up, _ = _cam_vectors(cam.elevation, heading)
    d = np.asarray(point, float) - anchor
    return float(d @ right * cam.ppm), float(-(d @ up) * cam.ppm)


# ---- worker process state
_W = {}


def _init(shapes, planes):
    _W["shapes"], _W["planes"] = shapes, planes
    native.lib()


def _work(settings):
    return native.render(_W["shapes"], _W["planes"], settings)


def bake(model: Model, out_dir, name: str | None = None, directions: int = 32,
         cam: Camera | None = None, light: Light | None = None, weather: Weather | None = None,
         quality: Quality | None = None, grade: post.Grade | None = None, ground: bool = True,
         size: tuple | None = None, columns: int = 8, procs: int | None = None, seed: int = 7,
         mounts: dict | None = None, headings: list | None = None) -> dict:
    """Render `directions` frames in parallel processes, post-process, pack sheets.

    Writes <name>.png (colour), <name>_pos.png (model position + part id),
    <name>_nrm.png (model-space normal) and <name>.json.
    `mounts` = {"turret": (x, y, z)} records per-frame pixel offsets of points
    on this model, e.g. where a separately baked turret sits on a hull.
    `headings` overrides the frame headings: a list of facing angles in degrees (screen
    angles when cam.screen_facing is set), one frame each.
    """
    mounts = {**model.mounts, **(mounts or {})}
    cam, light, weather = cam or Camera(), light or Light(), weather or Weather()
    quality, grade = quality or Quality(), grade or post.Grade()
    name = name or model.name
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    w, h = size or frame_size(model, cam, light, ground)
    shapes, planes, parts = model.pack()
    facings = list(headings) if headings is not None else [i * 360.0 / directions for i in range(directions)]
    directions = len(facings)
    headings = [yaw_for_screen_angle(f, cam.elevation) if cam.screen_facing else f for f in facings]
    jobs = [_settings(w, h, hd, model, cam, light, weather, quality, ground, seed) for hd in headings]

    procs = procs or os.cpu_count() or 1
    if procs > 1:
        with ProcessPoolExecutor(procs, initializer=_init, initargs=(shapes, planes)) as ex:
            results = list(ex.map(_work, jobs))
    else:
        _init(shapes, planes)
        results = [_work(j) for j in jobs]

    lo, hi = model.bounds()
    lo_a, hi_a = lo - model.anchor, hi - model.anchor
    cols = min(columns, directions)
    rows = math.ceil(directions / cols)
    colour = np.zeros((rows * h, cols * w, 4), np.uint8)
    posimg = np.zeros_like(colour)
    nrmimg = np.zeros_like(colour)
    for i, (rgba, depth, pos, nrm) in enumerate(results):
        r, c = divmod(i, cols)
        sl = (slice(r * h, (r + 1) * h), slice(c * w, (c + 1) * w))
        colour[sl] = post.process(rgba, depth, grade)
        hit = pos[..., 3] >= 0
        rel = (pos[..., :3] - model.anchor - lo_a) / np.maximum(hi_a - lo_a, 1e-6)
        p8 = np.zeros((h, w, 4), np.uint8)
        p8[..., :3] = np.clip(rel * 255 + 0.5, 0, 255).astype(np.uint8)
        p8[..., 3] = np.where(hit, pos[..., 3] + 1, 0).astype(np.uint8)
        p8[~hit, :3] = 0
        posimg[sl] = p8
        n8 = np.zeros((h, w, 4), np.uint8)
        n8[..., :3] = np.clip((nrm * 0.5 + 0.5) * 255 + 0.5, 0, 255).astype(np.uint8)
        n8[..., 3] = np.where(hit, 255, 0)
        nrmimg[sl] = n8

    Image.fromarray(colour).save(out / f"{name}.png", optimize=True)
    Image.fromarray(posimg).save(out / f"{name}_pos.png", optimize=True)
    Image.fromarray(nrmimg).save(out / f"{name}_nrm.png", optimize=True)

    meta = {
        "name": name,
        "directions": directions,
        "frame_size": [w, h],
        "columns": cols,
        "rows": rows,
        "anchor_px": [w / 2, h / 2],
        "anchor_model": model.anchor.tolist(),
        "heading": ("frame i faces facings[i] deg on screen" if cam.screen_facing else
                    "frame i faces i*360/directions deg; 0 = screen right, clockwise (Godot Vector2.angle)"),
        "facings": facings,
        "ppm": cam.ppm,
        "elevation": cam.elevation,
        "pos_bounds": [lo_a.tolist(), hi_a.tolist()],
        "parts": parts,
        "shape_count": len(model),
        "weather": asdict(weather),
        "mounts": {k: [project(p, hd, model.anchor, cam) for hd in headings] for k, p in (mounts or {}).items()},
        "camera_vectors": [
            {k: v.tolist() for k, v in zip(("right", "up"), _cam_vectors(cam.elevation, hd)[1:3])} for hd in headings
        ],
    }
    (out / f"{name}.json").write_text(json.dumps(meta, indent=1))
    return meta
