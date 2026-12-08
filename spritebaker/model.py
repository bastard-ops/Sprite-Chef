"""Models as lists of analytic solids.

Three shape kinds reach the tracer:
  * convex solids, stored as world-space half-spaces (boxes, wedges, extruded
    profiles, many-sided prisms, cones/frusta, any convex hull of points)
  * capsules
  * ellipsoids

Coordinates: metres, +x = forward, +y = left, +z = up, ground at z = 0.
"""
from __future__ import annotations

import copy
import math
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Iterable, Sequence

import numpy as np

from . import native

# ----------------------------------------------------------------- helpers

def rot(yaw: float = 0.0, pitch: float = 0.0, roll: float = 0.0) -> np.ndarray:
    """Rotation matrix from degrees: yaw about z, then pitch about y, then roll about x."""
    y, p, r = (math.radians(a) for a in (yaw, pitch, roll))
    cz, sz, cy, sy, cx, sx = math.cos(y), math.sin(y), math.cos(p), math.sin(p), math.cos(r), math.sin(r)
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    return Rz @ Ry @ Rx


def srgb_to_linear(c: Sequence[float]) -> np.ndarray:
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def color(c) -> np.ndarray:
    """'#rrggbb', (r, g, b) in 0-255, or (r, g, b) floats in 0-1, all sRGB -> linear."""
    if isinstance(c, str):
        c = c.lstrip("#")
        if len(c) == 3:
            c = "".join(ch * 2 for ch in c)
        c = [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    else:
        c = list(c)
        if max(c) > 1.0:
            c = [x / 255 for x in c]
    return srgb_to_linear(c)


# Patterns that read best in shared model space, so camo flows across parts.
MODEL_SPACE_PATTERNS = {"noise", "camo_blotch", "camo_digital", "camo_splinter", "camo_tiger",
                        "camo_ambush", "camo_brush", "rust", "grime", "chipped_paint", "gradient"}


@dataclass
class Mat:
    pattern: str = "solid"
    colors: Sequence = ("#808080",)
    scale: float = 1.0
    spec: float = 0.15
    rough: float = 0.6
    wear: float = 1.0          # edge-wear multiplier for this material
    params: Sequence[float] = (0, 0, 0, 0)
    space: str | None = None   # "model" or "local"; None = pick per pattern

    def with_(self, **kw) -> "Mat":
        m = copy.copy(self)
        for k, v in kw.items():
            setattr(m, k, v)
        return m


# ------------------------------------------------------------------ shapes

@dataclass(eq=False)
class Shape:
    kind: int
    mat: Mat
    part: str
    flags: int = 0
    planes: np.ndarray | None = None   # (N,4) n.x <= d, model space
    verts: np.ndarray | None = None    # (M,3) for bounds
    a: np.ndarray | None = None
    b: np.ndarray | None = None
    radius: float = 0.0
    R: np.ndarray | None = None        # ellipsoid rows = local axes
    tex_R: np.ndarray = field(default_factory=lambda: np.eye(3))   # rows = tex axes
    tex_t: np.ndarray = field(default_factory=lambda: np.zeros(3))
    params: Sequence[float] | None = None  # overrides mat.params (e.g. track sizes)

    def transformed(self, R: np.ndarray, t: np.ndarray) -> "Shape":
        """Apply x' = R x + t (R may be a reflection)."""
        s = copy.copy(self)
        t = np.asarray(t, float)
        if s.planes is not None:
            n = s.planes[:, :3] @ R.T
            d = s.planes[:, 3] + n @ t
            s.planes = np.column_stack([n, d])
        if s.verts is not None:
            s.verts = s.verts @ R.T + t
        if s.a is not None:
            s.a = R @ s.a + t
        if s.b is not None and s.kind == native.SH_CAPSULE:
            s.b = R @ s.b + t
        if s.R is not None:
            s.R = s.R @ R.T
        s.tex_R = s.tex_R @ R.T
        s.tex_t = R @ s.tex_t + t
        return s

    def bounds(self):
        if self.kind == native.SH_CONVEX:
            return self.verts.min(0), self.verts.max(0)
        if self.kind == native.SH_CAPSULE:
            lo = np.minimum(self.a, self.b) - self.radius
            hi = np.maximum(self.a, self.b) + self.radius
            return lo, hi
        # ellipsoid: half-extent along world axis k = |R^T diag(r) column|
        M = self.R.T * self.b  # columns scaled
        ext = np.sqrt((M ** 2).sum(1))
        return self.a - ext, self.a + ext


def hull_planes(pts: np.ndarray, tol: float = 1e-6) -> np.ndarray:
    """Half-spaces of the convex hull of a small point set (brute force)."""
    pts = np.asarray(pts, float)
    n = len(pts)
    i, j, k = np.array([(i, j, k) for i in range(n) for j in range(i + 1, n) for k in range(j + 1, n)]).T
    N = np.cross(pts[j] - pts[i], pts[k] - pts[i])
    L = np.linalg.norm(N, axis=1)
    ok = L > 1e-9
    N = N[ok] / L[ok, None]
    D = (N * pts[i[ok]]).sum(1)
    S = pts @ N.T - D  # (points, planes)
    scale = max(1e-3, float(np.abs(pts).max()))
    t = tol * scale
    out = []
    pos = (S <= t).all(0)
    neg = (S >= -t).all(0)
    out.append(np.column_stack([N[pos], D[pos]]))
    out.append(np.column_stack([-N[neg], -D[neg]]))
    P = np.vstack(out)
    # dedupe
    key = np.round(P / np.array([1, 1, 1, scale]), 5)
    _, uniq = np.unique(key, axis=0, return_index=True)
    return P[np.sort(uniq)]


def _extrude_planes(profile: np.ndarray, depth: float):
    """Convex 2D profile (x, z) extruded along y. Returns planes, verts (local)."""
    P = np.asarray(profile, float)
    # make counter-clockwise in (x, z)
    area = 0.5 * np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1])
    if area < 0:
        P = P[::-1]
    planes = []
    for i in range(len(P)):
        p0, p1 = P[i], P[(i + 1) % len(P)]
        e = p1 - p0
        nrm = np.array([e[1], 0.0, -e[0]])  # outward for CCW
        nrm /= np.linalg.norm(nrm)
        planes.append([*nrm, nrm[0] * p0[0] + nrm[2] * p0[1]])
    h = depth / 2
    planes += [[0, 1, 0, h], [0, -1, 0, h]]
    verts = np.array([[x, sy * h, z] for x, z in P for sy in (-1, 1)])
    return np.array(planes, float), verts


_AXIS_FROM_Y = {  # rotate a y-aligned local solid onto another axis
    "y": np.eye(3),
    "x": rot(yaw=-90),
    "z": rot(roll=90),
}


class Model:
    def __init__(self, name: str):
        self.name = name
        self.shapes: list[Shape] = []
        self._R = np.eye(3)
        self._t = np.zeros(3)
        self._mirror: list[np.ndarray] = []
        self._part = "body"
        self.part_names: list[str] = []
        self.anchor = np.zeros(3)          # model point that sits at the frame centre
        self.mounts: dict[str, np.ndarray] = {}

    # ---------------------------------------------------------- transform stack
    @contextmanager
    def at(self, pos=(0, 0, 0), rotation=None):
        R0, t0 = self._R, self._t
        Rl = np.eye(3) if rotation is None else np.asarray(rotation, float)
        self._t = R0 @ np.asarray(pos, float) + t0
        self._R = R0 @ Rl
        try:
            yield self
        finally:
            self._R, self._t = R0, t0

    @contextmanager
    def mirrored(self, axis: str = "y"):
        """Everything added inside is also added mirrored across the model's axis plane."""
        M = np.eye(3)
        M["xyz".index(axis), "xyz".index(axis)] = -1
        self._mirror.append(M)
        try:
            yield self
        finally:
            self._mirror.pop()

    @contextmanager
    def part(self, name: str):
        old = self._part
        self._part = name
        try:
            yield self
        finally:
            self._part = old

    def _add(self, s: Shape, pos, rotation):
        Rl = np.eye(3) if rotation is None else np.asarray(rotation, float)
        R = self._R @ Rl
        t = self._R @ np.asarray(pos, float) + self._t
        s = s.transformed(R, t)
        s.part = self._part
        out = [s]
        for M in self._mirror:
            out += [x.transformed(M, np.zeros(3)) for x in out]
        self.shapes.extend(out)
        return out

    # ------------------------------------------------------------------ solids
    def convex(self, points, mat: Mat, pos=(0, 0, 0), rotation=None, flags=0):
        pts = np.asarray(points, float)
        return self._add(Shape(native.SH_CONVEX, mat, "", flags, planes=hull_planes(pts), verts=pts), pos, rotation)

    def box(self, size, mat: Mat, pos=(0, 0, 0), rotation=None, flags=0):
        sx, sy, sz = (v / 2 for v in size)
        planes = np.array([[1, 0, 0, sx], [-1, 0, 0, sx], [0, 1, 0, sy], [0, -1, 0, sy], [0, 0, 1, sz], [0, 0, -1, sz]], float)
        verts = np.array([[x, y, z] for x in (-sx, sx) for y in (-sy, sy) for z in (-sz, sz)], float)
        return self._add(Shape(native.SH_CONVEX, mat, "", flags, planes=planes, verts=verts), pos, rotation)

    def extrude(self, profile, depth, mat: Mat, pos=(0, 0, 0), rotation=None, axis="y", flags=0, params=None):
        """Convex 2D profile in the (x, z) plane, extruded `depth` along `axis` (default y)."""
        planes, verts = _extrude_planes(profile, depth)
        s = Shape(native.SH_CONVEX, mat, "", flags, planes=planes, verts=verts, params=params)
        s = s.transformed(_AXIS_FROM_Y[axis], np.zeros(3))
        return self._add(s, pos, rotation)

    def wedge(self, length, width, h_back, h_front, mat: Mat, pos=(0, 0, 0), rotation=None, slope_top=True, flags=0):
        """Box whose height goes from h_back (at -x) to h_front (at +x); base at z=0."""
        L = length / 2
        prof = [(-L, 0), (L, 0), (L, h_front), (-L, h_back)]
        return self.extrude(prof, width, mat, pos, rotation, flags=flags)

    def prism(self, radius, length, mat: Mat, sides=16, axis="y", pos=(0, 0, 0), rotation=None, flags=0, params=None):
        """Cylinder as a many-sided prism. Texture w axis = cylinder axis."""
        ang = np.linspace(0, 2 * np.pi, sides, endpoint=False) + np.pi / sides
        prof = np.column_stack([np.cos(ang) * radius, np.sin(ang) * radius])
        planes, verts = _extrude_planes(prof, length)
        s = Shape(native.SH_CONVEX, mat, "", flags, planes=planes, verts=verts, params=params)
        s.tex_R = np.array([[1, 0, 0], [0, 0, 1], [0, 1, 0]], float)  # u=x, v=z, w=y(axis)
        s = s.transformed(_AXIS_FROM_Y[axis], np.zeros(3))
        return self._add(s, pos, rotation)

    def frustum(self, r0, r1, length, mat: Mat, sides=16, axis="z", pos=(0, 0, 0), rotation=None, flags=0):
        """Cone / truncated cone along axis, r0 at the start (-length/2), r1 at the end."""
        ang = np.linspace(0, 2 * np.pi, sides, endpoint=False) + np.pi / sides
        h = length / 2
        r1 = max(r1, 1e-3)
        pts = np.array([[np.cos(a) * r0, -h, np.sin(a) * r0] for a in ang] + [[np.cos(a) * r1, h, np.sin(a) * r1] for a in ang])
        s = Shape(native.SH_CONVEX, mat, "", flags, planes=hull_planes(pts), verts=pts)
        s.tex_R = np.array([[1, 0, 0], [0, 0, 1], [0, 1, 0]], float)
        s = s.transformed(_AXIS_FROM_Y[axis], np.zeros(3))
        return self._add(s, pos, rotation)

    def capsule(self, a, b, radius, mat: Mat, flags=0):
        s = Shape(native.SH_CAPSULE, mat, "", flags, a=np.asarray(a, float), b=np.asarray(b, float), radius=radius,
                  verts=np.array([a, b], float))
        d = s.b - s.a
        if np.linalg.norm(d) > 1e-9:  # tex w along the capsule
            w = d / np.linalg.norm(d)
            u = np.cross(w, [0, 0, 1] if abs(w[2]) < 0.9 else [1, 0, 0]); u /= np.linalg.norm(u)
            s.tex_R = np.array([u, np.cross(w, u), w])
            s.tex_t = s.a.copy()
        return self._add(s, (0, 0, 0), None)

    def ellipsoid(self, radii, mat: Mat, pos=(0, 0, 0), rotation=None, flags=0):
        s = Shape(native.SH_ELLIPSOID, mat, "", flags, a=np.zeros(3), b=np.asarray(radii, float), R=np.eye(3))
        return self._add(s, pos, rotation)

    def sphere(self, radius, mat: Mat, pos=(0, 0, 0), flags=0):
        return self.ellipsoid((radius, radius, radius), mat, pos, None, flags)

    def track(self, length, radius, width, mat: Mat, pos=(0, 0, 0), rotation=None, segments=10, link=0.16):
        """Track loop: a stadium profile (convex) extruded across its width, with a link pattern."""
        hl = length / 2 - radius
        prof = []
        for cx, a0 in ((hl, -np.pi / 2), (-hl, np.pi / 2)):
            for i in range(segments + 1):
                a = a0 + np.pi * i / segments
                prof.append((cx + radius * np.cos(a), radius * np.sin(a)))
        return self.extrude(prof, width, mat.with_(pattern="track_links", space="local"), pos, rotation,
                            params=(hl, radius, link, width))

    def merge(self, other: "Model", pos=(0, 0, 0), rotation=None, flags: int | None = None, parts=None):
        for s in other.shapes:
            if parts is not None and s.part not in parts:
                continue
            s2 = copy.copy(s)
            if flags is not None:
                s2.flags = flags
            old = self._part
            self._part = s.part
            self._add(s2, pos, rotation)
            self._part = old

    # ----------------------------------------------------------------- packing
    def bounds(self, camera_only=True):
        bs = [s.bounds() for s in self.shapes if not (camera_only and s.flags & native.F_NO_CAMERA)]
        lo = np.min([b[0] for b in bs], axis=0)
        hi = np.max([b[1] for b in bs], axis=0)
        return lo, hi

    def pack(self):
        """-> (shape struct array, flat plane array, part name list)."""
        names = list(dict.fromkeys(s.part for s in self.shapes))
        pattern_ids = {n: i for i, n in enumerate(native.pattern_names())}
        arr = np.zeros(len(self.shapes), native.SHAPE_DTYPE)
        planes = []
        nplanes = 0
        for i, s in enumerate(self.shapes):
            r = arr[i]
            m = s.mat
            if m.pattern not in pattern_ids:
                raise ValueError(f"unknown pattern {m.pattern!r}; known: {sorted(pattern_ids)}")
            r["type"] = s.kind
            r["flags"] = s.flags
            r["pattern"] = pattern_ids[m.pattern]
            cols = [color(c) for c in m.colors][:5] or [color("#808080")]
            r["ncolors"] = len(cols)
            for k in range(5):
                r["colors"][k] = cols[min(k, len(cols) - 1)]
            r["scale"], r["spec"], r["rough"], r["wear"] = m.scale, m.spec, m.rough, m.wear
            r["params"] = s.params if s.params is not None else m.params
            r["part_id"] = names.index(s.part)
            space = m.space or ("model" if m.pattern in MODEL_SPACE_PATTERNS else "local")
            if space == "model":
                r["tex_origin"], r["tex_axes"] = 0, np.eye(3).ravel()
            else:
                r["tex_origin"], r["tex_axes"] = s.tex_t, s.tex_R.ravel()
            lo, hi = s.bounds()
            r["bmin"], r["bmax"] = lo - 1e-4, hi + 1e-4
            if s.kind == native.SH_CONVEX:
                r["plane_start"], r["plane_count"] = nplanes, len(s.planes)
                planes.append(s.planes)
                nplanes += len(s.planes)
            elif s.kind == native.SH_CAPSULE:
                r["a"], r["b"], r["radius"] = s.a, s.b, s.radius
            else:
                r["a"], r["b"], r["rot"] = s.a, s.b, s.R.ravel()
        P = np.vstack(planes).astype(np.float32).ravel() if planes else np.zeros(4, np.float32)
        return arr, P, names

    def __len__(self):
        return len(self.shapes)

    # ------------------------------------------------------------------ wrecks
    def wrecked(self, kind: str = "burnt", seed: int = 1, remove_parts: Iterable[str] = ()) -> "Model":
        """Break the model up into a wreck. kinds: 'burnt', 'blown', 'tracks_off'.

        Works per part: each part gets a random rigid displacement scaled by how
        violent the wreck kind is; some loose parts are dropped.
        """
        rng = np.random.default_rng(seed)
        cfg = {"burnt": (0.03, 3.0, 0.05), "blown": (0.35, 25.0, 0.35), "tracks_off": (0.12, 8.0, 0.1)}[kind]
        move, angle, drop = cfg
        w = Model(f"{self.name}_wreck_{kind}")
        w.anchor = self.anchor.copy()
        w.part_names = self.part_names
        tilt = rot(yaw=rng.uniform(-6, 6), pitch=rng.uniform(-4, 4) * (2 if kind == "blown" else 1), roll=rng.uniform(-5, 5))
        parts = list(dict.fromkeys(s.part for s in self.shapes))
        for p in parts:
            if p in remove_parts:
                continue
            shapes = [s for s in self.shapes if s.part == p]
            structural = p in ("hull", "body", "lower_hull")
            loose = any(k in p for k in ("fender", "box", "era", "skirt", "light", "tool", "plate", "track", "wheel"))
            if loose and rng.random() < drop:
                continue
            if structural:
                R, t = np.eye(3), np.zeros(3)
            else:
                s_ = move * (1.6 if loose else 0.5)
                R = rot(*(rng.uniform(-angle, angle, 3) * (1.5 if loose else 0.5)))
                t = rng.uniform(-s_, s_, 3)
                t[2] = min(t[2], 0.02)  # settle downward
                if kind == "tracks_off" and "track" in p:
                    t = np.array([rng.uniform(-0.8, 0.8), np.sign(shapes[0].verts.mean(0)[1] if shapes[0].verts is not None else 1) * 0.7, -0.1])
                    R = rot(rng.uniform(-10, 10), 0, np.sign(t[1]) * 55)
            c = np.mean([np.mean(s.bounds(), axis=0) for s in shapes], axis=0)
            for s in shapes:
                s2 = s.transformed(np.eye(3), -c).transformed(R, c + t).transformed(tilt, np.zeros(3))
                w.shapes.append(s2)
        # sink so the lowest point touches the ground
        lo, _ = w.bounds()
        w.shapes = [s.transformed(np.eye(3), np.array([0, 0, -lo[2]])) for s in w.shapes]
        return w
