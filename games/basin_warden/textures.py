"""Basin Warden textures and effects: building faces and roofs are ray traced (seamless by
repeating their geometry past the tile edge), ground, sky, signs and effects are painted
from periodic (FFT) noise so every tile repeats without seams."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import bw
from spritebaker import Camera, F_EMISSIVE, Light, Mat, Model, Quality, Weather, native, post, rot
from spritebaker.bake import _settings

RNG = np.random.default_rng(91)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


# ---------------------------------------------------------------- noise helpers

def pnoise(h, w, beta=2.0, seed=0, aniso=(1.0, 1.0)):
    """Periodic 1/f^beta noise in [0,1]."""
    r = np.random.default_rng(seed)
    fy = np.fft.fftfreq(h)[:, None] * aniso[0]
    fx = np.fft.fftfreq(w)[None, :] * aniso[1]
    f = np.sqrt(fx * fx + fy * fy)
    f[0, 0] = 1
    spec = (r.normal(size=(h, w)) + 1j * r.normal(size=(h, w))) / f ** (beta / 2)
    spec[0, 0] = 0
    n = np.real(np.fft.ifft2(spec))
    n = (n - n.min()) / (n.max() - n.min())
    return n.astype(np.float32)


def hexrgb(c):
    c = c.lstrip("#")
    return np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


def ramp(t, stops):
    """t in [0,1] -> colour via [(pos, '#hex'), ...]."""
    t = np.clip(t, 0, 1)
    out = np.zeros(t.shape + (3,), np.float32)
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        m = (t >= p0) & (t <= p1)
        k = ((t - p0) / max(p1 - p0, 1e-6))[..., None]
        out[m] = (hexrgb(c0) * (1 - k) + hexrgb(c1) * k)[m]
    return out


def to8(rgb, a=None):
    rgb = np.clip(rgb, 0, 1)
    if a is None:
        return (rgb * 255 + 0.5).astype(np.uint8)
    return (np.concatenate([rgb, np.clip(a, 0, 1)[..., None]], -1) * 255 + 0.5).astype(np.uint8)


# ---------------------------------------------------------------- ray traced flats

def render_flat(m: Model, size_m, px, elev, sun_az, sun_el, look, centre=(0, 0, 0), light=None):
    cam = Camera(ppm=px / size_m, elevation=elev)
    light = light or Light(sun_azimuth=sun_az, sun_elevation=sun_el, sun_color=(1.0, 0.86, 0.72), sun_intensity=2.2,
                           sky_color=(0.62, 0.55, 0.78), sky_intensity=0.9, bounce_intensity=0.3)
    m.anchor = np.asarray(centre, float)
    shapes, planes, _ = m.pack()
    s = _settings(px, px, 0.0, m, cam, light, look.weather, Quality(supersample=4, shadow_rays=3, ao_rays=6), False, 3)
    native.lib()
    rgba, depth, _p, _n = native.render(shapes, planes, s)
    g = post.Grade(contrast=1.08, saturation=0.8, sharpen=0.3, edge_sharpen=0.3, depth_outline=0.15)
    img = post.process(rgba, depth, g)
    return img[..., :3].astype(np.float32) / 255


FACADES = [
    # (wall, trim, window frame, glass, storeys per 16 m, windows per 16 m, window w frac, window h frac, kind)
    ("#5a5560", "#3e3a44", "#2a272e", "#1b2430", 5, 5, 0.62, 0.55, "office"),
    ("#6e4538", "#4a2e26", "#2c2421", "#1a1e26", 5, 4, 0.45, 0.6, "brick"),
    ("#3e4656", "#2a3140", "#222833", "#223448", 8, 8, 0.86, 0.78, "glass"),
    ("#5d584c", "#403c34", "#2c2a26", "#1c2028", 4, 3, 0.5, 0.35, "industrial"),
    ("#7a6a5a", "#574a3e", "#302822", "#1d222a", 5, 4, 0.42, 0.55, "resi"),
    ("#4a2a30", "#2e1c20", "#1e1416", "#1a1214", 3, 2, 0.35, 0.25, "depot"),
]


def facade(k, look, px=256):
    wall_c, trim_c, frame_c, glass_c, storeys, cols, ww, wh, kind = FACADES[k]
    g = look.name == "gritty"
    pat = {"brick": "brick", "office": "concrete", "glass": "solid", "industrial": "corrugated", "resi": "plaster", "depot": "metal_plates"}[kind]
    wall = Mat(pat, [wall_c, trim_c], scale={"brick": 0.25, "corrugated": 0.4, "metal_plates": 2.0}.get(pat, 1.0), spec=0.12, rough=0.8,
               params=(0.9, 0, 0, 0))
    trim = Mat("concrete", [trim_c], spec=0.1)
    frame = Mat("solid", [frame_c], spec=0.4, rough=0.4)
    glass = Mat("glass", [glass_c, "#0a0c10"], spec=1.6, rough=0.05, wear=0)
    T = 16.0
    sh, cw = T / storeys, T / cols
    m = Model("facade")
    # wall slab, wider/taller than the tile so edges see their neighbours
    m.box((3 * T, 1.0, 3 * T), wall, pos=(0, 0.5, T / 2))
    lit = []
    r = np.random.default_rng(100 + k)
    for sy in range(-storeys, 2 * storeys):
        z0 = sy * sh
        if kind != "glass":
            m.box((3 * T, 0.35, 0.28), trim, pos=(0, -0.17, z0 + 0.14))          # floor band
        for cx in range(-cols, 2 * cols):
            x = -T / 2 + (cx + 0.5) * cw
            z = z0 + sh * 0.5 + (0.05 * sh if kind != "glass" else 0)
            w, h = cw * ww, sh * wh
            m.box((w + 0.24, 0.5, h + 0.24), frame, pos=(x, -0.05, z))
            m.box((w, 0.5, h), glass, pos=(x, 0.12, z))                      # recessed 0.12 m
            if kind == "glass":
                m.box((0.12, 0.3, h + 0.24), frame, pos=(x, -0.1, z))
            if kind in ("office", "resi", "brick"):
                m.box((w + 0.5, 0.35, 0.16), trim, pos=(x, -0.18, z - h / 2 - 0.1))    # sill
            if kind == "resi" and sy % 2 == 0 and cx % 2 == 0:
                m.box((w + 0.6, 0.9, 0.12), trim, pos=(x, -0.45, z - h / 2 - 0.05))     # balcony
                m.box((w + 0.6, 0.06, 0.55), frame, pos=(x, -0.88, z - h / 2 + 0.25))
            if kind == "office" and (cx + sy) % 4 == 1:
                m.box((0.9, 0.6, 0.6), Mat("vents", ["#4a4850"], scale=0.3), pos=(x + w / 2 - 0.3, -0.3, z - h / 2 - 0.4))  # AC unit
            if 0 <= cx < cols and 0 <= sy < storeys:
                lit.append((x, z, w, h))
        if kind in ("industrial", "depot"):
            for cx in range(-cols, 2 * cols):
                x = -T / 2 + cx * cw
                m.box((0.35, 0.4, sh), frame, pos=(x, -0.15, z0 + sh / 2))            # columns
    if kind == "depot":
        m.box((3 * T, 0.3, 0.6), Mat("hazard", ["#c99a1c", "#1e1c1a"], scale=0.4), pos=(0, -0.2, 2.0))
    img = render_flat(m, T, px, 0.01, 250, 32, look, centre=(0, 0, T / 2))
    # periodic grime and rain streaks
    n = pnoise(px, px, 2.2, seed=k)
    streak = pnoise(px, px, 2.0, seed=50 + k, aniso=(0.08, 1.0))
    grime = (0.55 if g else 0.2)
    img *= (1 - grime * 0.35 * (n - 0.5) - grime * 0.4 * np.clip(streak - 0.55, 0, 1))[..., None]
    # emissive windows
    em = np.zeros((px, px, 3), np.float32)
    pal = ["#ffcf86", "#9ff0ff", "#ffb2d6", "#fff0c4", "#ffd9a0"]
    s = px / T
    for (x, z, w, h) in lit:
        if r.random() < (0.38 if kind != "depot" else 0.15):
            c = hexrgb(pal[r.integers(len(pal))]) * (0.55 + 0.45 * r.random())
            x0, x1 = int((x - w / 2 + T / 2) * s) + 1, int((x + w / 2 + T / 2) * s) - 1
            y0, y1 = int((T - (z + h / 2)) * s) + 1, int((T - (z - h / 2)) * s) - 1
            y0, y1 = max(0, y0), min(px, y1)
            if y1 <= y0:
                continue
            # blinds / interior variation
            if x1 - x0 < 3 or y1 - y0 < 3:
                continue
            shade = (0.75 + 0.25 * np.linspace(0, 1, y1 - y0))[:, None, None]
            shade = shade * (0.85 + 0.15 * pnoise(y1 - y0, x1 - x0, 1.0, seed=int(abs(x) * 7 + abs(z) * 13))[..., None])
            em[y0:y1, x0:x1] = c * shade
            img[y0:y1, x0:x1] = img[y0:y1, x0:x1] * 0.4 + c * 0.6
    return to8(img), to8(em)


def roof(look, px=256):
    T = 16.0
    m = Model("roof")
    deck = Mat("solid", ["#3e3c44"], spec=0.05, rough=0.9)
    m.box((3 * T, 3 * T, 0.5), deck, pos=(0, 0, -0.25))
    metal = Mat("vents", ["#6a6870"], scale=0.35, spec=0.4)
    box = Mat("metal_plates", ["#5e5a62", "#4c4850"], scale=1.0, params=(0.8, 0, 0, 0), spec=0.3)
    r = np.random.default_rng(5)
    for (x, y, w, d, h) in [(-4.5, 3.5, 3.2, 2.2, 1.4), (4.0, -4.6, 2.4, 2.4, 1.1), (5.2, 4.8, 1.6, 3.6, 0.9)]:
        m.box((w, d, h), box, pos=(x, y, h / 2))
        m.box((w * 0.8, d * 0.8, 0.12), metal, pos=(x, y, h + 0.06))
        m.prism(0.5, 0.25, Mat("grate", ["#3a3a3c", "#0e0e10"], scale=0.3, params=(0.3, 0, 0, 0)), sides=14, axis="z", pos=(x, y, h + 0.15))
    m.box((2.6, 1.8, 0.6), Mat("glass", ["#5a7080", "#1a2028"], spec=1.4, rough=0.1), pos=(-4.0, -3.5, 0.3), rotation=rot(roll=8))
    for i in range(5):   # pipes
        m.prism(0.14, 6.0, Mat("solid", ["#6e6a64"], spec=0.4), sides=8, axis="x", pos=(0.5, -0.5 + i * 0.35, 0.16))
    # tar seams and patched membrane
    for i in range(-2, 3):
        m.box((3 * T, 0.12, 0.02), Mat("solid", ["#24222a"]), pos=(0, i * T / 4 + T / 8, 0.01))
    m.box((3.4, 2.6, 0.02), Mat("solid", ["#34323a"]), pos=(3.0, 1.2, 0.012))
    m.box((1.2, 1.2, 0.9), Mat("concrete", ["#5a5660"]), pos=(0.5, 4.8, 0.45))   # stair hut
    m.box((1.4, 1.4, 0.1), Mat("solid", ["#3a3840"]), pos=(0.5, 4.8, 0.95))
    img = render_flat(m, T, px, 89.9, 200, 50, look, centre=(0, 0, 0))
    n = pnoise(px, px, 1.8, seed=11)
    fine = pnoise(px, px, 0.6, seed=12)
    img *= (0.82 + 0.3 * n + 0.12 * (fine - 0.5))[..., None]
    l = img.mean(-1, keepdims=True)
    img = l + (img - l) * 0.45
    return to8(img)


def rubble(look, px=128):
    T = 8.0
    m = Model("rubble")
    m.box((3 * T, 3 * T, 0.4), Mat("solid", ["#5a5250"]), pos=(0, 0, -0.2))
    r = np.random.default_rng(7)
    mats = [Mat("concrete", ["#7a7270"], spec=0.05), Mat("concrete", ["#5e5654"], spec=0.05), Mat("brick", ["#7a4a3a", "#5a3a30"], scale=0.2),
            Mat("solid", ["#3a3438"]), Mat("rust", ["#5a3a2a", "#8a4a22", "#3a2418"], scale=0.2)]
    for i in range(170):
        x, y = r.uniform(-T / 2, T / 2, 2)
        s = r.uniform(0.15, 0.7)
        for ox in (-T, 0, T):
            for oy in (-T, 0, T):
                m.box((s * r.uniform(0.6, 1.6), s * r.uniform(0.6, 1.4), s * 0.6), mats[i % len(mats)], pos=(x + ox, y + oy, s * 0.2),
                      rotation=rot(yaw=float((i * 37) % 360), pitch=float((i * 13) % 30 - 15), roll=float((i * 7) % 24 - 12)))
    for i in range(6):   # rebar
        x, y = r.uniform(-T / 2, T / 2, 2)
        a = r.uniform(0, 360)
        for ox in (-T, 0, T):
            for oy in (-T, 0, T):
                m.prism(0.04, 2.2, Mat("rust", ["#6a3a22", "#8a4a22"], scale=0.1), sides=6, axis="x", pos=(x + ox, y + oy, 0.35), rotation=rot(yaw=a, pitch=10))
    img = render_flat(m, T, px, 89.9, 200, 45, look)
    return to8(img)


# ---------------------------------------------------------------- painted tiles

def ground(look, px=128):
    tiles = []
    g = look.name == "gritty"
    # asphalt
    n1, n2, n3 = pnoise(px, px, 1.2, 1), pnoise(px, px, 2.4, 2), pnoise(px, px, 0.3, 3)
    a = ramp(0.35 + 0.4 * n2 + 0.25 * n3, [(0, "#1f1a24"), (0.5, "#2e2834"), (1, "#454050")])
    crack = np.abs(pnoise(px, px, 2.6, 4) - 0.5) < 0.008
    a[crack] *= 0.45
    stain = np.clip((pnoise(px, px, 3.0, 5) - 0.62) * 4, 0, 1)
    a *= (1 - 0.35 * stain)[..., None]
    tiles.append(a)
    # sidewalk slabs: 4x4 grid per tile (periodic)
    yy, xx = np.mgrid[0:px, 0:px]
    cell = px // 4
    seam = ((xx % cell) < 2) | ((yy % cell) < 2)
    tint = np.zeros((px, px), np.float32)
    r = np.random.default_rng(9)
    for i in range(4):
        for j in range(4):
            tint[i * cell:(i + 1) * cell, j * cell:(j + 1) * cell] = r.uniform(-0.06, 0.06)
    s = ramp(0.45 + 0.3 * pnoise(px, px, 1.0, 6) + tint, [(0, "#5a5048"), (0.5, "#82766a"), (1, "#a89a8a")])
    s[seam] *= 0.55
    s *= (1 - 0.3 * np.clip((pnoise(px, px, 2.5, 7) - 0.6) * 4, 0, 1))[..., None]
    tiles.append(s)
    # plaza: stone tiles with brass inlay cross
    cell = px // 8
    seam = ((xx % cell) < 1) | ((yy % cell) < 1)
    p = ramp(0.5 + 0.35 * pnoise(px, px, 1.4, 8), [(0, "#8a7a62"), (0.5, "#b8a684"), (1, "#d8c8a4")])
    p[seam] *= 0.7
    inlay = (np.abs(xx - px / 2) < 4) | (np.abs(yy - px / 2) < 4)
    p[inlay] = ramp(0.5 + 0.4 * pnoise(px, px, 0.5, 9), [(0, "#a8782a"), (1, "#f0b440")])[inlay]
    p *= (1 - 0.25 * np.clip((pnoise(px, px, 2.5, 10) - 0.6) * 4, 0, 1))[..., None]
    tiles.append(p)
    # park grass with clover and litter
    gr = ramp(0.2 + 0.6 * pnoise(px, px, 0.8, 11) + 0.2 * pnoise(px, px, 2.5, 12),
              [(0, "#1e3a1e"), (0.45, "#2f5a2c"), (0.8, "#4a7a3a"), (1, "#6a8a44")])
    dirt = np.clip((pnoise(px, px, 2.8, 13) - 0.62) * 5, 0, 1)
    gr = gr * (1 - dirt[..., None]) + hexrgb("#4a3a2c") * dirt[..., None]
    for _ in range(14):
        x, y = r.integers(0, px, 2)
        gr[y % px, x % px] = hexrgb(["#c84a5a", "#e0c040", "#d0d0c8"][r.integers(3)])
    tiles.append(gr)
    # asphalt 2 (patched)
    a2 = ramp(0.35 + 0.4 * pnoise(px, px, 2.2, 14) + 0.25 * pnoise(px, px, 0.3, 15), [(0, "#24202a"), (0.5, "#34303c"), (1, "#4a4654")])
    patch = pnoise(px, px, 3.2, 16) > 0.6
    a2[patch] = a2[patch] * 0.75 + hexrgb("#1a1820") * 0.25
    tiles.append(a2)
    # steel grate
    gt = np.full((px, px, 3), hexrgb("#141218"), np.float32)
    bar = ((xx % 8) < 3) | ((yy % 16) < 2)
    gt[bar] = ramp(0.4 + 0.5 * pnoise(px, px, 1.0, 17), [(0, "#3a3842"), (1, "#6a6670")])[bar]
    gt *= (1 - 0.3 * np.clip((pnoise(px, px, 2.6, 18) - 0.55) * 4, 0, 1))[..., None]
    tiles.append(gt)
    return to8(np.concatenate(tiles, 1))


SIGNS = [("NOVA LUX", "#ff3fa4"), ("HOTEL ORBIT", "#3ff2ff"), ("LUCKY 9", "#ffb13f"), ("MOMO RAMEN", "#ff7a3a"),
         ("SKY TAXI", "#ffd23f"), ("VOLTA", "#b06bff"), ("PALM ARC", "#7dff6a"), ("ZENITH BAR", "#ff5a7a")]


def signs(look, w=512, h=128):
    sheet = Image.new("RGB", (w, h * len(SIGNS)), (0, 0, 0))
    r = np.random.default_rng(4)
    for i, (txt, col) in enumerate(SIGNS):
        c = tuple(int(v * 255) for v in hexrgb(col))
        base = pnoise(h, w, 1.5, 30 + i)
        panel = ramp(0.3 + 0.5 * base, [(0, "#0e0b12"), (1, "#241e2a")])
        im = Image.fromarray(to8(panel))
        d = ImageDraw.Draw(im)
        d.rectangle((3, 3, w - 4, h - 4), outline=(60, 54, 66), width=5)
        size = 70
        f = ImageFont.truetype(FONT, size)
        while d.textlength(txt, font=f) > w - 60:
            size -= 2
            f = ImageFont.truetype(FONT, size)
        # neon tube glow: blurred layers
        glow = Image.new("RGB", (w, h), (0, 0, 0))
        gd = ImageDraw.Draw(glow)
        tw = gd.textlength(txt, font=f)
        pos = ((w - tw) / 2, (h - size) / 2 - 6)
        gd.text(pos, txt, font=f, fill=c)
        gd.rectangle((12, 12, w - 13, h - 13), outline=c, width=3)
        g1 = np.array(glow.filter(ImageFilter.GaussianBlur(10)), np.float32) * 1.6
        g2 = np.array(glow.filter(ImageFilter.GaussianBlur(3)), np.float32) * 1.2
        core = Image.new("RGB", (w, h), (0, 0, 0))
        cd = ImageDraw.Draw(core)
        cd.text(pos, txt, font=f, fill=tuple(int(v * 0.35 + 255 * 0.65) for v in c))
        cd.rectangle((12, 12, w - 13, h - 13), outline=tuple(int(v * 0.5 + 127) for v in c), width=1)
        out = np.array(im, np.float32) + g1 + g2 + np.array(core, np.float32) * 0.9
        if look.name == "gritty" and i in (2, 5):   # a dead tube or two
            x0 = int(pos[0] + tw * r.uniform(0.3, 0.7))
            out[:, x0:x0 + 26] = out[:, x0:x0 + 26] * 0.25 + np.array(im, np.float32)[:, x0:x0 + 26] * 0.75
        out *= (0.9 + 0.1 * pnoise(h, w, 2.0, 40 + i))[..., None]
        sheet.paste(Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)), (0, i * h))
    return np.array(sheet)


def sky(look, w=1024, h=512):
    yy = np.linspace(0, 1, h)[:, None] * np.ones((1, w))
    img = ramp(yy, [(0, "#1a0f2e"), (0.35, "#3e1f4c"), (0.62, "#8a3a52"), (0.8, "#d8643f"), (1, "#ffb065")])
    haze = pnoise(h, w, 2.4, 60, aniso=(1.0, 0.25))
    img = img * (0.9 + 0.2 * haze[..., None])
    r = np.random.default_rng(3)
    for layer, (col, base, var, lit, fog) in enumerate([("#5a3a5e", 0.42, 0.25, 0.02, 0.55), ("#3a2540", 0.55, 0.22, 0.04, 0.3),
                                                        ("#221626", 0.7, 0.2, 0.07, 0.0)]):
        x = 0
        while x < w:
            bw_ = int(r.uniform(18, 60) * (1 + layer * 0.3))
            top = int(h * (base - r.uniform(0, var)))
            c = hexrgb(col)
            x1 = min(w, x + bw_)
            img[top:, x:x1] = c * (1 - fog) + img[top:, x:x1] * fog
            # setback crown or spire
            if r.random() < 0.4 and top > 40:
                cw = max(4, bw_ // 3)
                cx = x + bw_ // 2 - cw // 2
                t2 = top - int(r.uniform(10, 40))
                img[t2:top, cx:cx + cw] = c * (1 - fog) + img[t2:top, cx:cx + cw] * fog
            if r.random() < 0.3:
                img[max(0, top - 30):top, x + bw_ // 2:x + bw_ // 2 + 2] = c
                img[max(0, top - 31), x + bw_ // 2:x + bw_ // 2 + 2] = hexrgb("#ff3344")
            # windows
            for wy in range(top + 6, h, 6):
                for wx in range(x + 3, x1 - 3, 5):
                    if r.random() < lit:
                        img[wy:wy + 2, wx:wx + 2] = hexrgb(["#ffcf86", "#9ff0ff", "#ffb2d6"][r.integers(3)]) * (1 - fog * 0.6)
            x = x1 + int(r.uniform(0, 6))
    smog = np.clip(1 - np.abs(yy - 0.82) * 5, 0, 1) * (0.5 + 0.5 * pnoise(h, w, 2.0, 61, aniso=(1, 0.2)))
    img = img * (1 - 0.35 * smog[..., None]) + hexrgb("#e08a5a") * 0.35 * smog[..., None]
    return to8(img)


# ---------------------------------------------------------------- effects

def fireball(px, t, seed, fire=True):
    """One effect frame. t in [0,1] life. Returns RGBA float."""
    yy, xx = (np.mgrid[0:px, 0:px] + 0.5) / px * 2 - 1
    n = pnoise(px, px, 2.2, seed)
    n2 = pnoise(px, px, 1.4, seed + 1)
    rad = 0.35 + 0.55 * t ** 0.6
    d = np.sqrt(xx ** 2 + (yy * 1.05) ** 2) / rad + (n - 0.5) * 0.7 + (n2 - 0.5) * 0.25
    mask = np.clip((1 - d) * 6, 0, 1)
    nz = np.sqrt(np.clip(1 - np.clip(d, 0, 1) ** 2, 0, 1))
    shade = np.clip(0.55 + 0.45 * (-xx * 0.5 - yy * 0.6 + nz * 0.6) / rad, 0, 1.2)
    if fire:
        heat = np.clip((1 - d) * 1.6 * (1 - t) + (n - 0.5) * 0.5, 0, 1)
        col = ramp(heat, [(0, "#2a1a1e"), (0.25, "#7a2a18"), (0.5, "#e0561c"), (0.75, "#ffb040"), (1, "#fff6d0")])
        smoke = ramp(shade * 0.7, [(0, "#1c1418"), (1, "#5a4a4e")])
        k = np.clip((t - 0.4) * 2.0, 0, 1)
        col = col * (1 - k) + smoke * k
        col = col * (0.7 + 0.5 * shade[..., None] * (k + (1 - k) * 0.4))
    else:
        col = ramp(shade * (0.75 + 0.3 * n2), [(0, "#2e2630"), (0.5, "#5e5460"), (1, "#a6969c")])
    return col, mask


def fx_boom(px=128, frames=12):
    out = np.zeros((px, px * frames, 4), np.uint8)
    for i in range(frames):
        col, a = fireball(px, i / (frames - 1), 200 + i % 3, True)
        out[:, i * px:(i + 1) * px] = to8(col, a)
    return out


def fx_smoke(px=96, frames=8):
    out = np.zeros((px, px * frames, 4), np.uint8)
    for i in range(frames):
        col, a = fireball(px, 0.15 + 0.85 * i / (frames - 1), 300, False)
        out[:, i * px:(i + 1) * px] = to8(col, a * 0.95)
    return out


def glow_dot(px, core, halo, rx=1.0, ry=1.0, hot=0.35):
    yy, xx = (np.mgrid[0:px, 0:px] + 0.5) / px * 2 - 1
    d = np.sqrt((xx / rx) ** 2 + (yy / ry) ** 2)
    a = np.clip(1 - d, 0, 1) ** 1.6
    k = np.clip(1 - d / hot, 0, 1)
    col = hexrgb(halo) * (1 - k[..., None]) + hexrgb(core) * k[..., None]
    return col, np.clip(a * 1.4, 0, 1)


def fx_proj(px=64):
    specs = [("#fff6d0", "#ffc040", 1.0, 0.35, 0.45), ("#ffe0ec", "#ff2a6a", 0.75, 0.75, 0.4), ("#ffffff", "#8ff0ff", 0.85, 0.55, 0.45),
             ("#e8ffff", "#38e8ff", 0.95, 0.95, 0.35), ("#fff0c0", "#ff7a2a", 0.95, 0.6, 0.4), ("#d8ffff", "#20c8d8", 0.8, 0.5, 0.3),
             ("#6aa8b0", "#16585e", 0.8, 0.5, 0.3), ("#ffffff", "#ffd890", 1.0, 1.0, 0.55)]
    out = np.zeros((px, px * len(specs), 4), np.uint8)
    for i, (c, h, rx, ry, hot) in enumerate(specs):
        col, a = glow_dot(px, c, h, rx, ry, hot)
        if i in (5, 6):   # mines: a hard disc with a light
            yy, xx = (np.mgrid[0:px, 0:px] + 0.5) / px * 2 - 1
            disc = np.sqrt(xx ** 2 + (yy / 0.55) ** 2) < 0.7
            col[disc] = col[disc] * 0.5 + hexrgb("#2a2e34") * 0.5
            a[disc] = 1
        out[:, i * px:(i + 1) * px] = to8(col, a)
    return out


def fx_spark(px=16):
    col, a = glow_dot(px, "#ffffff", "#ffffff", 1, 1, 0.5)
    return to8(col, a)


def build(out, look_name="gritty"):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    look = bw.LOOKS[look_name]
    atlas = {}
    for k in range(6):
        c, e = facade(k, look)
        bw.save(np.dstack([c, np.full(c.shape[:2], 255, np.uint8)]), out / f"facade{k}.png")
        bw.save(np.dstack([e, np.full(e.shape[:2], 255, np.uint8)]), out / f"facade{k}_e.png")
        atlas[f"facade{k}"] = {"file": f"facade{k}.png", "w": 256, "h": 256}
        atlas[f"facade{k}_e"] = {"file": f"facade{k}_e.png", "w": 256, "h": 256}
        print("facade", k, flush=True)
    def opaque(a):
        return np.dstack([a, np.full(a.shape[:2], 255, np.uint8)])
    bw.save(opaque(roof(look)), out / "roof.png"); atlas["roof"] = {"file": "roof.png", "w": 256, "h": 256}
    bw.save(opaque(rubble(look)), out / "rubble.png"); atlas["rubble"] = {"file": "rubble.png", "w": 128, "h": 128}
    print("roof, rubble", flush=True)
    bw.save(opaque(ground(look)), out / "ground.png")
    atlas["ground"] = {"file": "ground.png", "w": 768, "h": 128, "tile": 128, "tiles": ["asphalt", "sidewalk", "plaza", "park", "asphalt2", "grate"]}
    bw.save(opaque(signs(look)), out / "signs.png"); atlas["signs"] = {"file": "signs.png", "w": 512, "h": 1024, "count": 8}
    bw.save(opaque(sky(look)), out / "sky.png"); atlas["sky"] = {"file": "sky.png", "w": 1024, "h": 512}
    bw.save(fx_boom(), out / "fx_boom.png"); atlas["fx_boom"] = {"file": "fx_boom.png", "w": 1536, "h": 128, "frames": 12, "cell": 128}
    bw.save(fx_smoke(), out / "fx_smoke.png"); atlas["fx_smoke"] = {"file": "fx_smoke.png", "w": 768, "h": 96, "frames": 8, "cell": 96}
    bw.save(fx_proj(), out / "fx_proj.png")
    atlas["fx_proj"] = {"file": "fx_proj.png", "w": 512, "h": 64, "names": ["bul", "bolt", "missile", "mortar", "rocket", "mine", "mine2", "flash"]}
    bw.save(fx_spark(), out / "fx_spark.png"); atlas["fx_spark"] = {"file": "fx_spark.png", "w": 16, "h": 16}
    return atlas


if __name__ == "__main__":
    import json
    out = Path(sys.argv[1])
    a = build(out, sys.argv[2] if len(sys.argv) > 2 else "gritty")
    (out / "tex_atlas.json").write_text(json.dumps(a, indent=1))
    print("done")
