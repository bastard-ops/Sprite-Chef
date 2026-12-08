"""Post pass: tone mapping, shared colour grade, depth-based sharpening,
colour bleed into transparent pixels (so mipmaps don't get dark edges)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Grade:
    """One grade shared by every sheet in a project so units sit together."""
    exposure: float = 1.0
    contrast: float = 1.06
    saturation: float = 0.95
    lift: tuple = (0.0, 0.0, 0.0)
    gamma: tuple = (1.0, 1.0, 1.0)
    gain: tuple = (1.0, 1.0, 1.0)
    sharpen: float = 0.45          # unsharp amount on flat areas
    edge_sharpen: float = 1.2      # extra amount at depth edges
    depth_outline: float = 0.35    # darkening on the far side of depth steps
    outline_depth: float = 0.25    # metres of depth step for a full outline
    bleed_iterations: int = 24


def aces(x: np.ndarray) -> np.ndarray:
    a, b, c, d, e = 2.51, 0.03, 2.43, 0.59, 0.14
    return np.clip((x * (a * x + b)) / (x * (c * x + d) + e), 0, 1)


def linear_to_srgb(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def _shift(a: np.ndarray, dy: int, dx: int) -> np.ndarray:
    p = np.pad(a, ((1, 1), (1, 1)) + ((0, 0),) * (a.ndim - 2), mode="edge")
    h, w = a.shape[:2]
    return p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]


def _blur3(a: np.ndarray) -> np.ndarray:
    k = {(-1, -1): 1, (-1, 0): 2, (-1, 1): 1, (0, -1): 2, (0, 0): 4, (0, 1): 2, (1, -1): 1, (1, 0): 2, (1, 1): 1}
    return sum(w * _shift(a, dy, dx) for (dy, dx), w in k.items()) / 16.0


def grade_colour(c: np.ndarray, g: Grade) -> np.ndarray:
    c = aces(c * g.exposure)
    c = linear_to_srgb(c)
    lift, gamma, gain = (np.asarray(v, np.float32) for v in (g.lift, g.gamma, g.gain))
    c = gain * (c + lift * (1 - c))
    c = np.power(np.clip(c, 0, 1), 1 / gamma)
    luma = (c * np.array([0.2126, 0.7152, 0.0722], np.float32)).sum(-1, keepdims=True)
    c = luma + (c - luma) * g.saturation
    c = (c - 0.5) * g.contrast + 0.5
    return np.clip(c, 0, 1)


def bleed(rgb: np.ndarray, alpha: np.ndarray, iterations: int) -> np.ndarray:
    """Spread colour outward into alpha==0 pixels."""
    rgb = rgb.copy()
    known = alpha > 0
    if not known.any():
        return rgb
    for _ in range(iterations):
        if known.all():
            break
        acc = np.zeros_like(rgb)
        cnt = np.zeros(alpha.shape, np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            k = _shift(known.astype(np.float32), dy, dx)
            acc += _shift(rgb, dy, dx) * k[..., None]
            cnt += k
        grow = (~known) & (cnt > 0)
        rgb[grow] = acc[grow] / cnt[grow, None]
        known = known | grow
    rgb[~known] = rgb[known].mean(0)
    return rgb


def process(rgba: np.ndarray, depth: np.ndarray, g: Grade) -> np.ndarray:
    """Premultiplied linear RGBA + depth -> straight-alpha sRGB uint8 RGBA."""
    a = rgba[..., 3]
    c = np.where(a[..., None] > 1e-6, rgba[..., :3] / np.maximum(a[..., None], 1e-6), 0)
    c = grade_colour(c, g)

    model = depth > 0
    if model.any():
        far = np.where(model, depth, depth[model].max() + 10 * g.outline_depth)
        # how much farther this pixel is than its nearest neighbour (0..1)
        step = np.zeros_like(far)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            step = np.maximum(step, far - _shift(far, dy, dx))
        edge = np.clip(step / g.outline_depth, 0, 1)
        blurred = _blur3(c)
        amt = (g.sharpen + g.edge_sharpen * _blur3(edge[..., None])) * model[..., None]
        c = np.clip(c + amt * (c - blurred), 0, 1)
        c = c * (1 - g.depth_outline * (edge * model)[..., None])

    c = bleed(c, a, g.bleed_iterations)
    out = np.concatenate([c, a[..., None]], -1)
    return (np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)
