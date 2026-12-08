"""ctypes bridge to the C tracer. Builds the shared library on first use."""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
_SRC = _HERE.parent / "csrc" / "tracer.c"
_EXT = {"win32": ".dll", "darwin": ".dylib"}.get(sys.platform, ".so")
_LIB_PATH = Path(os.environ.get("SPRITEBAKER_LIB", _HERE / f"_tracer{_EXT}"))

# numpy mirrors of the C structs (all fields are 4 bytes, so no padding)
SHAPE_DTYPE = np.dtype([
    ("type", "<i4"), ("flags", "<i4"), ("plane_start", "<i4"), ("plane_count", "<i4"),
    ("pattern", "<i4"), ("ncolors", "<i4"), ("part_id", "<i4"), ("pad", "<i4"),
    ("colors", "<f4", (5, 3)),
    ("scale", "<f4"), ("spec", "<f4"), ("rough", "<f4"), ("wear", "<f4"),
    ("params", "<f4", (4,)),
    ("a", "<f4", (3,)), ("b", "<f4", (3,)), ("radius", "<f4"),
    ("rot", "<f4", (9,)),
    ("tex_origin", "<f4", (3,)), ("tex_axes", "<f4", (9,)),
    ("bmin", "<f4", (3,)), ("bmax", "<f4", (3,)),
])

RENDER_DTYPE = np.dtype([
    ("width", "<i4"), ("height", "<i4"), ("ss", "<i4"), ("shadow_rays", "<i4"),
    ("ao_rays", "<i4"), ("seed", "<i4"), ("use_ground", "<i4"), ("pad", "<i4"),
    ("origin", "<f4", (3,)), ("fwd", "<f4", (3,)), ("right", "<f4", (3,)), ("up", "<f4", (3,)),
    ("sun_dir", "<f4", (3,)), ("sun_color", "<f4", (3,)), ("sky_color", "<f4", (3,)), ("bounce_color", "<f4", (3,)),
    ("sun_radius", "<f4"), ("ao_dist", "<f4"), ("ground_z", "<f4"), ("shadow_opacity", "<f4"),
    ("dirt", "<f4"), ("dirt_height", "<f4"), ("edge_wear", "<f4"), ("snow", "<f4"),
    ("burn", "<f4"), ("rain", "<f4"), ("wet", "<f4"), ("pad2", "<f4"),
    ("dirt_color", "<f4", (3,)), ("snow_color", "<f4", (3,)),
])

SH_CONVEX, SH_CAPSULE, SH_ELLIPSOID = 0, 1, 2
F_NO_CAMERA, F_NO_SHADOW, F_GROUND_SHADOW_ONLY, F_EMISSIVE = 1, 2, 4, 8


def _compilers():
    """Candidate compile commands, first that works wins. CC overrides."""
    out, src = str(_LIB_PATH), str(_SRC)
    unix = ["-O3", "-ffast-math", "-fPIC", "-shared", "-o", out, src]
    if sys.platform != "win32":
        unix.append("-lm")
    if os.environ.get("CC"):
        return [[os.environ["CC"], *unix]]
    cands = [["gcc", *unix], ["clang", *unix], ["cc", *unix]]
    if sys.platform == "win32":
        # MSVC (run from a "Developer Command Prompt"), then MinGW gcc / clang
        cands.insert(0, ["cl", "/nologo", "/O2", "/fp:fast", "/LD", src, f"/Fe:{out}",
                         f"/Fo:{_LIB_PATH.parent}\\"])
    return cands


def build_library(force: bool = False) -> Path:
    if not force and _LIB_PATH.exists() and _LIB_PATH.stat().st_mtime >= _SRC.stat().st_mtime:
        return _LIB_PATH
    errors = []
    for cmd in _compilers():
        if shutil.which(cmd[0]) is None:
            errors.append(f"{cmd[0]}: not found")
            continue
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode == 0 and _LIB_PATH.exists():
            return _LIB_PATH
        errors.append(f"{cmd[0]}: {r.stderr.strip() or r.stdout.strip()}")
    raise RuntimeError("Could not compile csrc/tracer.c. Install gcc/clang (e.g. MSYS2 MinGW, LLVM) "
                       "or run from a Visual Studio Developer Command Prompt, or set CC.\n" + "\n".join(errors))


_lib = None


def lib():
    global _lib
    if _lib is None:
        L = ctypes.CDLL(str(build_library()))
        L.sb_render.restype = ctypes.c_int
        L.sb_render.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_int,
                                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        L.sb_pattern_name.restype = ctypes.c_char_p
        L.sb_pattern_name.argtypes = [ctypes.c_int]
        if L.sb_shape_size() != SHAPE_DTYPE.itemsize or L.sb_render_size() != RENDER_DTYPE.itemsize:
            raise RuntimeError("C struct layout does not match the Python dtypes")
        _lib = L
    return _lib


def pattern_names() -> list[str]:
    L = lib()
    return [L.sb_pattern_name(i).decode() for i in range(L.sb_pattern_count())]


def render(shapes: np.ndarray, planes: np.ndarray, settings: np.ndarray):
    """Render one frame. Returns (rgba premultiplied linear, depth, pos+part, normal)."""
    w, h = int(settings["width"]), int(settings["height"])
    shapes = np.ascontiguousarray(shapes, SHAPE_DTYPE)
    planes = np.ascontiguousarray(planes, np.float32)
    settings = np.ascontiguousarray(settings, RENDER_DTYPE).reshape(1)
    rgba = np.zeros((h, w, 4), np.float32)
    depth = np.zeros((h, w), np.float32)
    pos = np.zeros((h, w, 4), np.float32)
    nrm = np.zeros((h, w, 3), np.float32)
    rc = lib().sb_render(shapes.ctypes.data, len(shapes), planes.ctypes.data, len(planes) // 4,
                         settings.ctypes.data, rgba.ctypes.data, depth.ctypes.data,
                         pos.ctypes.data, nrm.ctypes.data)
    if rc != 0:
        raise RuntimeError(f"sb_render failed ({rc})")
    return rgba, depth, pos, nrm
