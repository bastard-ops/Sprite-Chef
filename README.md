# Sprite baker

Offline sprite baker for RTS-style games. Models are written in Python as lists of
analytic solids, ray traced by a small C library (called in-process through ctypes),
post-processed, and packed into direction sheets. The game only draws flat sprites.

```
pip install -e .                      # or add the repo to PYTHONPATH
python -m spritebaker bake            # bakes the assets listed in bake.toml (only what changed)
python -m spritebaker bake --quick    # fast low-quality preview
python -m spritebaker list            # registered assets
python -m spritebaker patterns        # the 51 texture patterns
python examples/preview.py godot/units preview.png
```

## Using it in another game

```
cd my-game
python -m spritebaker init            # writes bake.toml and models/crate.py
python -m spritebaker bake
```

* **`bake.toml`** holds one project's look: `[camera]` (pixels per metre, elevation),
  `[light]`, `[quality]`, `[grade]` and default `[weather]`. Keep `ppm` the same for
  every asset in a game so units share a scale. `[project] out` is where sheets go;
  `godot_project` points at the folder holding `project.godot`.
* **Assets** are functions that return a `Model`, registered with `@asset`:

  ```python
  @asset("tank_hull", mounts={"turret": (0.35, 0, 1.72)},
         variants={"winter": {"args": {"palette": "winter"}, "weather": Weather(snow=0.55)}})
  def tank_hull(palette="woodland"): ...
  ```
  `directions`, `ground` (turrets use `False`), `weather`, `mounts` and `variants` are per asset.
* **Incremental**: each asset's geometry, settings and the renderer source are hashed into
  `<out>/.bake_cache.json`; unchanged assets are skipped. `--force` re-bakes everything.
* **Godot import**: with `godot_project` set, the baker writes a `.import` file next to each
  sheet: lossless, mipmaps on the colour sheet, and no filtering, mipmaps or alpha-border
  fixing on the position/normal sheets (they hold data). Copy `godot/addons/sprite_baker`
  into the game and enable it; it adds *Project > Tools > Sprite Baker: Bake changed sprites*
  (set `sprite_baker/python` and `sprite_baker/config` in Project Settings).

Needs Python 3.11+, numpy, Pillow and a C compiler. The library builds itself on first
import (`spritebaker/_tracer.so|.dylib|.dll`). It tries `CC` if set, then on Windows MSVC
`cl` (run from a Visual Studio "Developer Command Prompt"), then `gcc` / `clang`
(MSYS2 MinGW or LLVM both work).

Godot: the demo targets Godot 4.3 or later, including the .NET/mono builds. The addon is
plain GDScript and a canvas_item shader, so no C# is needed.

## Claude plugin

`claude-plugin/` packages the baker as a Claude Code plugin with one skill, `sprite-baker`. With it, any
Claude session can write models for a game, bake them with that game's `bake.toml`, and export
them for Godot 4.3 or a plain-JavaScript Canvas game. In Claude Code:

```
/plugin marketplace add bastard-ops/sprite-chef
/plugin install sprite-chef@sprite-chef
```

Then ask for sprites ("make a supply truck for my RTS"), or run `/sprite-chef:sprite-baker`.
On first use the skill installs the baker into `~/.sprite-chef`: a clone of this repo, a Python
3.11+ venv, and a C compiler. If no compiler is found, it falls back to `zig cc` from PyPI, which
needs no admin rights. If nothing can be installed locally, it can add a GitHub Actions workflow
(`bake-sprites.yml`) that bakes in the cloud and commits the sheets back to the game repo.

The helper is plain Python and can be run by hand:
`python claude-plugin/skills/sprite-baker/scripts/sprite_chef.py doctor|setup|run|preview|install-godot|install-ci`.

## Pipeline

1. **Model (Python, `spritebaker/model.py`)**: three shape kinds reach the tracer:
   convex solids (`box`, `wedge`, `extrude`, `prism` for cylinders, `frustum` for cones,
   `convex` for any point hull, `track` for a stadium extrusion with a link pattern),
   `capsule`, `ellipsoid`. A transform stack (`with m.at(pos, rot)`), mirroring
   (`with m.mirrored("y")`) and named parts (`with m.part("era_3")`) keep 300-600 shape
   models short. Turrets are separate models with their own sheet.
2. **Materials**: `Mat(pattern, colors≤5, scale, spec, rough, wear, params)`. The pattern
   (51 of them, see `pattern_names()`) is evaluated in C at the 3D hit point. Camo-type
   patterns default to model space so they flow across parts.
3. **Tracer (C, `csrc/tracer.c`)**: BVH, analytic intersections, stratified supersampling,
   soft sun shadows (jittered rays), ambient occlusion, Blinn specular, and per-render
   weathering (`Weather`: dirt by height, edge wear, snow, burn, rain streaks, wet).
   The ground plane is invisible except for the soft shadow, which is baked into the sprite.
4. **Directions**: frame *i* faces `i * 360/N` degrees in Godot's convention (0 = screen
   right, clockwise). Frames render in parallel processes.
5. **Post pass (`spritebaker/post.py`)**: ACES tone mapping, one shared `Grade` for the
   whole project, depth-based sharpening and outline, colour bleed into transparent pixels.
6. **Outputs per sheet**: `name.png` colour, `name_pos.png` (RGB = model-space position,
   A = part id + 1), `name_nrm.png` model-space normals, `name.json` (frame size, grid,
   anchor, position bounds, part names, per-frame mount offsets such as where the turret sits).

## Animated characters

`spritebaker/rig.py` is a small humanoid rig: a `Pose` gives the pelvis and spine, head,
and hand and foot targets, and two-bone IK places the arms and legs. A builder function
turns a `Pose` into a `Model` by adding shapes in each bone's frame. `spritebaker/anim.py`
bakes one posed model per frame in every direction with `bake_character()`: one colour sheet per
animation (`<name>_<anim>.png`, a row per direction, a column per frame), all cropped to one
shared frame size and anchor, plus `<name>.json` (fps, loop, events such as the arrow release
frame, `feet_px` = where the ground point sits in a frame).

`examples/archers.py` builds an elven archer and a barbarian archer with idle, walk, attack,
aim, hit and die in 8 directions: `python examples/archers.py [--quick]` writes to `out/archers`.

## Plain JavaScript / Canvas 2D (`web/`)

For single-file HTML games drawn with the Canvas 2D API and no libraries:

```
python -m spritebaker export-web --demo          # or add a [web] section to bake.toml
```

* `sprites.js` sets `window.SPRITE_SHEETS`, holding each sheet's frames, directions, anchor,
  turret mount offsets per hull frame and part names. With `embed = true` (the default) the
  PNGs are inlined as base64 data URIs, so the game works offline from `file://`; paste both
  scripts into your HTML or load them with `<script src>`. `--files` writes PNGs instead
  (serve over http: browsers block reading pixels of `file://` images, which turns effects off).
* `spritebaker.js` (no dependencies): `await SpriteBaker.load()` returns `{name: Sheet}`.
  `sheet.frameIndex(angle)` uses the same convention as `Math.atan2(dy, dx)` on a y-down
  canvas; `sheet.draw(ctx, x, y, angle, scale)` draws a frame with its ground anchor at x, y.
  `new SpriteBaker.Unit(sheets, {hull, turret, x, y})` draws hull + turret at the baked mount
  offset, with `heading`, `turretHeading`, `fire()`, `hit(px, py)`, `hullFx.setMud(m)`,
  `hullFx.setPartSpent("era_3")`. Wrecks and paint variants are just other sheet names.
* Effects: Canvas 2D has no shaders, so hit marks, mud, used-up reactive armour and gun recoil
  are done on the CPU from the position sheet. Each unit only redoes this when its frame or
  effects change, and caches the result. Wet hulls (needs normals) are Godot-only.
* `web/demo.html` is a single self-contained page: tanks driving, turrets tracking the mouse,
  click to hit, F fire, W winter paint, M mud, E spend reactive armour.

## Godot (`godot/`)

`godot/` is a small Godot 4 project with the addon in `addons/sprite_baker`:

* `SheetLayer`: a Node2D that draws one sheet with `draw_texture_rect_region`, frame =
  `posmod(round(heading / (TAU/N)), N)`.
* `RtsUnit`: a hull layer plus a turret layer placed at the hull's per-frame mount offset.
* `unit_damage.gdshader`: reads the position buffer for hit marks (`hit()` / `add_damage`),
  mud by height, wet hulls, used-up reactive armour (`set_part_spent("era_3")`) and gun recoil.
* `demo/demo.tscn`: the example tank in 8 headings plus the wrecks.

Terrain is not ray traced; paint it procedurally in 2D.

## Status

The Godot scripts and shader have not been run in Godot yet. The wrecks are a first
pass: parts are displaced randomly per part.
