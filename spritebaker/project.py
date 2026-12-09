"""Game projects: a bake.toml, an asset registry, incremental re-bakes, Godot import files.

A game keeps its models in ordinary Python files that register assets:

    from spritebaker import asset, Weather

    @asset("tank_hull", variants={"winter": {"args": {"palette": "winter"}, "weather": Weather(snow=0.5)}})
    def tank_hull(palette="woodland"):
        ...
        return model

and a bake.toml next to them:

    [project]
    models = ["units/*.py"]
    out = "godot/units"          # where sheets go
    godot_project = "godot"      # folder holding project.godot (for .import files)

    [camera]   ppm = 14  elevation = 38
    [light]    sun_elevation = 48
    [quality]  supersample = 4
    [grade]    saturation = 0.95
    [weather]  dirt = 0.5          # default weather for every asset

`python -m spritebaker bake` then re-bakes only assets whose geometry,
settings or renderer changed.
"""
from __future__ import annotations

import dataclasses
import glob
import hashlib
import importlib.util
import json
import sys
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

import importlib
bakemod = importlib.import_module(__package__ + ".bake")  # the package re-exports bake() under the same name
from . import post
from .model import Model

_HERE = Path(__file__).resolve().parent
_RENDERER_FILES = [_HERE.parent / "csrc" / "tracer.c", _HERE / "post.py", _HERE / "bake.py", _HERE / "model.py"]


@dataclass
class Asset:
    name: str
    build: Callable[..., Model]
    directions: int = 32
    ground: bool = True
    args: dict = field(default_factory=dict)
    weather: bakemod.Weather | None = None
    mounts: dict | None = None
    seed: int = 7


REGISTRY: dict[str, Asset] = {}


def asset(name: str, directions: int = 32, ground: bool = True, weather: bakemod.Weather | None = None,
          mounts: dict | None = None, variants: dict | None = None, seed: int = 7, **args):
    """Register a model-building function as a bakeable asset.

    variants = {"winter": {"args": {...}, "weather": Weather(...), "directions": 16}}
    registers extra assets named <name>_<suffix> built with those overrides.
    """
    def deco(fn):
        REGISTRY[name] = Asset(name, fn, directions, ground, dict(args), weather, mounts, seed)
        for suffix, v in (variants or {}).items():
            REGISTRY[f"{name}_{suffix}"] = Asset(
                f"{name}_{suffix}", fn, v.get("directions", directions), v.get("ground", ground),
                {**args, **v.get("args", {})}, v.get("weather", weather), v.get("mounts", mounts), v.get("seed", seed))
        return fn
    return deco


# ------------------------------------------------------------------ config

def _dc(cls, d: dict):
    names = {f.name for f in dataclasses.fields(cls)}
    unknown = set(d) - names
    if unknown:
        raise ValueError(f"unknown {cls.__name__} settings: {sorted(unknown)}")
    return cls(**{k: tuple(v) if isinstance(v, list) else v for k, v in d.items()})


@dataclass
class Project:
    root: Path
    models: list[str]
    out: Path
    godot_project: Path | None
    camera: bakemod.Camera
    light: bakemod.Light
    quality: bakemod.Quality
    grade: post.Grade
    weather: bakemod.Weather
    columns: int = 8
    procs: int | None = None
    web: dict | None = None      # [web] section: out, embed, include_pos, demo

    @classmethod
    def load(cls, path: str | Path = "bake.toml") -> "Project":
        path = Path(path).resolve()
        cfg = tomllib.loads(path.read_text())
        root = path.parent
        p = cfg.get("project", {})
        gp = p.get("godot_project")
        return cls(
            root=root,
            models=p.get("models", ["*.py"]),
            out=root / p.get("out", "out"),
            godot_project=(root / gp) if gp else None,
            camera=_dc(bakemod.Camera, cfg.get("camera", {})),
            light=_dc(bakemod.Light, cfg.get("light", {})),
            quality=_dc(bakemod.Quality, cfg.get("quality", {})),
            grade=_dc(post.Grade, cfg.get("grade", {})),
            weather=_dc(bakemod.Weather, cfg.get("weather", {})),
            columns=p.get("columns", 8),
            procs=p.get("procs"),
            web=cfg.get("web"),
        )

    def load_models(self):
        REGISTRY.clear()
        sys.path.insert(0, str(self.root))
        for pattern in self.models:
            for f in sorted(glob.glob(str(self.root / pattern), recursive=True)):
                name = "sb_models_" + hashlib.md5(f.encode()).hexdigest()[:8]
                spec = importlib.util.spec_from_file_location(name, f)
                mod = importlib.util.module_from_spec(spec)
                sys.modules[name] = mod
                spec.loader.exec_module(mod)
        return dict(REGISTRY)


# ------------------------------------------------------------------ caching

def _renderer_hash() -> str:
    h = hashlib.sha256()
    for f in _RENDERER_FILES:
        h.update(f.read_bytes())
    return h.hexdigest()


def _settings_json(obj) -> str:
    return json.dumps(dataclasses.asdict(obj), sort_keys=True, default=str)


def asset_hash(a: Asset, model: Model, proj: Project, weather: bakemod.Weather, quality: bakemod.Quality) -> str:
    shapes, planes, parts = model.pack()
    h = hashlib.sha256()
    h.update(shapes.tobytes())
    h.update(planes.tobytes())
    h.update(json.dumps(parts).encode())
    h.update(np.asarray(model.anchor, np.float64).tobytes())
    h.update(json.dumps({k: list(map(float, v)) for k, v in {**model.mounts, **(a.mounts or {})}.items()}, sort_keys=True).encode())
    for s in (proj.camera, proj.light, quality, proj.grade, weather):
        h.update(_settings_json(s).encode())
    h.update(f"{a.directions}|{a.ground}|{a.seed}|{proj.columns}".encode())
    h.update(_renderer_hash().encode())
    return h.hexdigest()


# ------------------------------------------------------------ godot import

_IMPORT = """[remap]

importer="texture"
type="CompressedTexture2D"

[deps]

source_file="{src}"

[params]

compress/mode=0
compress/high_quality=false
compress/lossy_quality=0.7
compress/hdr_compression=1
compress/normal_map=0
compress/channel_pack=0
mipmaps/generate={mips}
mipmaps/limit=-1
roughness/mode=0
roughness/src_normal=""
process/fix_alpha_border={fix}
process/premult_alpha=false
process/normal_map_invert_y=false
process/hdr_as_srgb=false
process/hdr_clamp_exposure=false
process/size_limit=0
detect_3d/compress_to=0
"""


def write_godot_imports(proj: Project, name: str):
    """Lossless import for all three sheets; mipmaps on the colour sheet only.
    The position/normal sheets hold data, so they must stay unfiltered and unaltered."""
    if proj.godot_project is None:
        return
    for suffix, mips, fix in (("", "true", "true"), ("_pos", "false", "false"), ("_nrm", "false", "false")):
        png = proj.out / f"{name}{suffix}.png"
        imp = png.with_suffix(".png.import")
        try:
            res = "res://" + png.resolve().relative_to(proj.godot_project.resolve()).as_posix()
        except ValueError:
            return  # output is outside the Godot project
        text = _IMPORT.format(src=res, mips=mips, fix=fix)
        if imp.exists():
            old = imp.read_text()
            if "[params]" in old and old.split("[params]")[1].strip() == text.split("[params]")[1].strip():
                continue
            # keep Godot's own uid / dest lines, replace only our params
            head = old.split("[params]")[0]
            text = head + "[params]" + text.split("[params]")[1]
        imp.write_text(text)


# -------------------------------------------------------------------- run

def run(proj: Project, only: list[str] | None = None, force: bool = False, quick: bool = False, log=print) -> dict:
    assets = proj.load_models()
    if only:
        missing = [n for n in only if n not in assets]
        if missing:
            raise SystemExit(f"unknown assets: {missing}. Known: {sorted(assets)}")
        assets = {n: assets[n] for n in only}
    proj.out.mkdir(parents=True, exist_ok=True)
    cache_file = proj.out / ".bake_cache.json"
    cache = json.loads(cache_file.read_text()) if cache_file.exists() else {}
    quality = bakemod.Quality(supersample=2, shadow_rays=1, ao_rays=1) if quick else proj.quality
    report = {}
    for name, a in assets.items():
        model = a.build(**a.args)
        weather = a.weather or proj.weather
        key = asset_hash(a, model, proj, weather, quality)
        outputs = [proj.out / f"{name}{s}" for s in (".png", "_pos.png", "_nrm.png", ".json")]
        if not force and cache.get(name) == key and all(o.exists() for o in outputs):
            report[name] = "up to date"
            log(f"  {name}: up to date")
            continue
        t = time.time()
        bakemod.bake(model, proj.out, name, directions=a.directions, cam=proj.camera, light=proj.light,
                     weather=weather, quality=quality, grade=proj.grade, ground=a.ground,
                     columns=proj.columns, procs=proj.procs, seed=a.seed, mounts=a.mounts)
        write_godot_imports(proj, name)
        cache[name] = key
        cache_file.write_text(json.dumps(cache, indent=1, sort_keys=True))
        report[name] = f"baked in {time.time() - t:.1f}s ({len(model)} shapes)"
        log(f"  {name}: {report[name]}")
    if proj.web is not None:
        export_web(proj, log=log)
    return report


def export_web(proj: Project, out: str | Path | None = None, embed: bool | None = None,
               include_pos: bool | None = None, demo: bool | None = None, names=None, log=print) -> Path:
    from . import web
    cfg = proj.web or {}
    unknown = set(cfg) - {"out", "embed", "include_pos", "demo", "global_name"}
    if unknown:
        raise ValueError(f"unknown [web] settings: {sorted(unknown)}")
    dest = Path(out) if out else proj.root / cfg.get("out", "web")
    path = web.export(proj.out, dest, names=names,
                      embed=cfg.get("embed", True) if embed is None else embed,
                      include_pos=cfg.get("include_pos", True) if include_pos is None else include_pos,
                      global_name=cfg.get("global_name", "SPRITE_SHEETS"),
                      demo=cfg.get("demo", False) if demo is None else demo)
    log(f"  web export: {path}")
    return path
