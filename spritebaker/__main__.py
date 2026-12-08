"""Command line:

  python -m spritebaker bake     [-c bake.toml] [names...] [--force] [--quick]
  python -m spritebaker list     [-c bake.toml]
  python -m spritebaker patterns
  python -m spritebaker init     [folder]      # write a starter bake.toml + model file
  python -m spritebaker export-web [-c bake.toml] [names...] [--out web] [--files] [--no-pos] [--demo]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

STARTER_TOML = """[project]
models = ["models/*.py"]
out = "sprites"
# godot_project = "."      # folder with project.godot; writes .import files next to each sheet

[camera]
ppm = 14           # pixels per metre, keep it the same for every asset in a game
elevation = 38     # camera angle above the ground, degrees

[light]
sun_azimuth = 150
sun_elevation = 48

[quality]
supersample = 4
shadow_rays = 2
ao_rays = 3

[grade]
saturation = 0.95
contrast = 1.06

[weather]
dirt = 0.5
edge_wear = 0.35
rain = 0.25

# Uncomment for plain-JavaScript Canvas games: after each bake, write sprites.js
# (sheets embedded as base64, works from file://) and spritebaker.js into `out`.
# [web]
# out = "web"
# embed = true
# include_pos = true    # needed for hit marks, mud, used-up armour and recoil
# demo = false
"""

STARTER_MODEL = '''from spritebaker import Mat, Model, Weather, asset


@asset("crate", directions=8, variants={"snow": {"weather": Weather(snow=0.6, rain=0)}})
def crate():
    m = Model("crate")
    m.box((1.2, 1.2, 1.0), Mat("crate", ["#8a6a43", "#5e4a30"]), pos=(0, 0, 0.5))
    return m
'''


def main(argv=None):
    ap = argparse.ArgumentParser(prog="spritebaker")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bake", help="bake assets that changed")
    b.add_argument("names", nargs="*")
    b.add_argument("-c", "--config", default="bake.toml")
    b.add_argument("--force", action="store_true", help="re-bake even if nothing changed")
    b.add_argument("--quick", action="store_true", help="low-quality preview bake")
    ls = sub.add_parser("list", help="list registered assets")
    ls.add_argument("-c", "--config", default="bake.toml")
    sub.add_parser("patterns", help="list procedural texture patterns")
    wx = sub.add_parser("export-web", help="export baked sheets for a plain-JavaScript Canvas game")
    wx.add_argument("names", nargs="*")
    wx.add_argument("-c", "--config", default="bake.toml")
    wx.add_argument("--out", help="output folder (default: [web] out, or 'web')")
    wx.add_argument("--files", action="store_true", help="separate PNGs instead of base64 data URIs (needs http)")
    wx.add_argument("--no-pos", action="store_true", help="leave out position sheets (no hit marks/mud/recoil)")
    wx.add_argument("--demo", action="store_true", help="also write demo.html, a single self-contained page")
    ini = sub.add_parser("init", help="write a starter bake.toml and model file")
    ini.add_argument("folder", nargs="?", default=".")
    a = ap.parse_args(argv)

    if a.cmd == "patterns":
        from .native import pattern_names
        print("\n".join(pattern_names()))
        return 0
    if a.cmd == "init":
        root = Path(a.folder)
        (root / "models").mkdir(parents=True, exist_ok=True)
        for path, text in ((root / "bake.toml", STARTER_TOML), (root / "models" / "crate.py", STARTER_MODEL)):
            if path.exists():
                print(f"exists, left alone: {path}")
            else:
                path.write_text(text)
                print(f"wrote {path}")
        return 0

    from .project import Project, run
    proj = Project.load(a.config)
    if a.cmd == "export-web":
        from .project import export_web
        export_web(proj, out=a.out, embed=False if a.files else None, include_pos=False if a.no_pos else None,
                   demo=True if a.demo else None, names=a.names or None)
        return 0
    if a.cmd == "list":
        for name, asset in sorted(proj.load_models().items()):
            print(f"{name:32s} {asset.directions:3d} dirs  ground={asset.ground}")
        return 0
    t = time.time()
    print(f"baking into {proj.out}")
    run(proj, a.names or None, force=a.force, quick=a.quick)
    print(f"done in {time.time() - t:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
