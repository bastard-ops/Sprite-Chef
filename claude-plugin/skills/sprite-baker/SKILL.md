---
name: sprite-baker
description: Make game sprites with the Sprite-Chef offline baker. Write 3D models as Python solids, bake them into lit direction sprite sheets with a project's bake.toml, and export them for Godot 4.3 or a plain-JavaScript Canvas game. Use for RTS or top-down units, vehicles, turrets, buildings, props, wrecks and animated characters.
---

# Sprite-Chef sprite baker

Sprite-Chef ([github.com/bastard-ops/sprite-chef](https://github.com/bastard-ops/sprite-chef)) bakes
pre-rendered sprites. A model is a Python function that places analytic solids (boxes, prisms,
capsules...) with procedural materials. A small C ray tracer renders it from N headings with soft
shadows, ambient occlusion and weathering. The baker then packs the frames into sheets the game
draws as flat sprites.

The helper script is `scripts/sprite_chef.py` in this skill's folder. Installed as a plugin, that is:

```
${CLAUDE_PLUGIN_ROOT}/skills/sprite-baker/scripts/sprite_chef.py
```

Call it `SC` below: `python SC <command>` (use `python3` on macOS/Linux). It needs only the standard
library, so any Python 3 can run it.

## 1. Make sure the baker is installed

```
python SC doctor
```

If it prints `status READY`, go to step 2. Otherwise run:

```
python SC setup
```

`setup` puts everything in `~/.sprite-chef` (set `SPRITE_CHEF_HOME` to move it). It:

1. clones sprite-chef (or downloads a zip if git is missing),
2. makes a Python 3.11+ venv and installs the baker and its numpy and Pillow dependencies,
3. finds a C compiler (gcc, clang, cc, or MSVC `cl` inside a Visual Studio Developer Prompt) and
   builds the tracer. **If there is no compiler, or it fails, it installs Zig from PyPI into the
   venv and uses `zig cc` instead.** This needs no admin rights and works on Windows, macOS and Linux.

Options: `--ref <branch>` installs a sprite-chef branch or tag, `--src <path>` uses a checkout the
user already has, and `--zig` forces Zig. Re-run `setup` to update. It rebuilds the tracer too.

If Python itself is missing or older than 3.11, `setup` tries `py -3.1x`, `python3.1x`, then
[uv](https://docs.astral.sh/uv/) to download one. If all of that fails it prints the install
command for the OS. Ask the user before running a system package install such as `winget`, `brew`
or `apt`. If installing isn't possible at all, use cloud baking (section 6).

`doctor` also lists optional features: `export-web` (the Canvas export, in `main`) and
`animated characters`. If a feature the task needs shows `False`, the installed sprite-chef is
older than `main`, so run `python SC setup` to update. For a feature that only exists on an
unmerged branch, use `setup --ref <branch>`. At the time of writing, animated characters are
still on an unmerged branch, `claude/project-thread-vx1p01`. Run `setup` again without
`--ref` to go back to `main`.

## 2. Set up the game project (once per game)

Find the game's `bake.toml`. If there is none, create one at the game root:

```
python SC run init <game_dir>       # writes bake.toml and models/crate.py
```

Then edit `bake.toml` for the target:

* **Godot 4.3**: set `out` to a folder inside the Godot project (e.g. `"units"`, or
  `"godot/units"` if the bake.toml sits above the Godot folder) and set `godot_project` to the
  folder holding `project.godot`. The baker then writes lossless `.import` files next to each
  sheet. Install the editor addon with
  `python SC install-godot <godot_dir> --config <bake.toml path relative to godot_dir>`.
  This copies `addons/sprite_baker`, enables it and points it at the venv's Python, so
  *Project > Tools > Sprite Baker: Bake changed sprites* works in the editor. Read
  [reference/godot.md](reference/godot.md) for the nodes and the damage shader.
* **Plain-JS Canvas game** (one HTML file, no libraries): add a `[web]` section so every bake also
  writes `sprites.js` (sheets as base64, works from `file://`) and `spritebaker.js`. Read
  [reference/canvas.md](reference/canvas.md) for the drawing API and how to inline both
  scripts into a single-file game.

Keep `[camera] ppm` the same for every asset in one game, so all units share a scale. Pick it from
the game's look: about 12-16 px/m for RTS vehicles, and 40-48 for characters that should be
about 55 px tall. A full key reference is in [reference/bake-toml.md](reference/bake-toml.md).

## 3. Write models

Models are ordinary `.py` files matched by `[project] models` in `bake.toml`. Read
[reference/model-api.md](reference/model-api.md) before writing one. It covers axes, solids,
materials, the 51 patterns, parts, mounts, variants, wrecks and characters. In short:

```python
from spritebaker import Mat, Model, Weather, asset, rot

@asset("supply_truck", directions=16, mounts={"crane": (-1.2, 0, 1.6)},
       variants={"desert": {"args": {"paint": "#b39a6b"}}})
def supply_truck(paint="#4b5320"):
    m = Model("supply_truck")
    body = Mat("metal_plates", [paint, "#2c2a22"], params=(0.9, 0, 0, 0))
    with m.part("cab"):
        m.box((1.4, 2.2, 1.5), body, pos=(1.6, 0, 1.25))
    with m.mirrored("y"), m.part("wheels"):
        for x in (-1.4, 1.6):
            m.prism(0.45, 0.35, Mat("tyre", ["#1d1c1a"]), axis="y", pos=(x, 1.0, 0.45))
    return m
```

The model is in metres, +x is the nose, +y is left and +z is up. The ground is z = 0.

Good models have 50-600 shapes. Build them in layers: big masses first, then bevels and wedges,
then small detail (hatches, lights, bolts, tools). That detail is what reads well at sprite scale.

## 4. Bake and look at the result

```
python SC run bake -c <game>/bake.toml --quick          # fast preview while iterating
python SC run bake -c <game>/bake.toml                  # final quality; only changed assets
python SC run bake -c <game>/bake.toml supply_truck --force
python SC run list -c <game>/bake.toml                  # registered assets
python SC run patterns                                  # material pattern names
```

Always look at the result after a bake. `python SC preview <out_dir> -o preview.png` writes a
contact sheet with 8 headings of every sheet at 2x on a ground colour (`--names a b`,
`--headings 4`, `--scale 1`, `--ground "#c2b280"`). Open it with the Read tool. Check that the
silhouette reads at game size, nothing floats or sinks into the ground, the colours hold up after
the grade, and turret mounts line up with the hull. Fix the model and re-bake. Only changed assets
are re-rendered.

A full bake renders `directions` frames per asset in parallel. 32 directions of a 400-shape tank
take tens of seconds. Animated characters take minutes. Run long bakes in the background.

## 5. Export to the game

* **Godot**: nothing extra. Sheets, JSON and `.import` files are already in the project. Use
  `RtsUnit` (hull plus turret) or `SheetLayer` (one sheet) as in [reference/godot.md](reference/godot.md).
  After an update to sprite-chef, re-run `install-godot` to refresh the addon.
* **Canvas**: the `[web]` section exports on every bake, or run it by hand:
  `python SC run export-web -c <game>/bake.toml [--files] [--demo]`. To keep a game as one HTML
  file, paste `spritebaker.js` and then `sprites.js` into `<script>` tags before the game code, or
  have a build step do it (see [reference/canvas.md](reference/canvas.md)).

## 6. Cloud baking (no local Python or compiler)

Use this when the user's machine can't install Python or a compiler, or when they'd rather not.

* **GitHub Actions**: if the game lives in a GitHub repo, run
  `python SC install-ci <game_repo_root> --config <bake.toml path from repo root>`. This writes
  `.github/workflows/bake-sprites.yml`. On every push that changes a model or `bake.toml`, GitHub's
  Linux runner bakes, commits the sheets (and the web export) back to the branch, and attaches them
  to the run. It can also be started by hand from the Actions tab, with a "force" option. Only
  `install-ci` itself needs Python on the user's machine. Without Python, copy
  `templates/bake-sprites.yml` from this skill and replace `__CONFIG__`, `__WATCH__` (a YAML list
  of model globs) and `__REF__` (`main`). The workflow needs *Settings > Actions > General >
  Workflow permissions* set to read and write.
* **Claude Code on the web** (claude.ai/code): its cloud containers have Python and gcc, so
  `setup` works there as is. Bake in a cloud session on the game repo, then commit the sheets.

## Gotchas

* Frame *i* faces `i * 360 / directions` degrees, with 0 = screen right and clockwise. That is
  Godot's `Vector2.angle()` and `Math.atan2(dy, dx)` on a y-down canvas.
* Turrets are separate assets with `ground=False` and their own sheet. The hull records where the
  turret sits in each frame through `mounts={"turret": (x, y, z)}`, and the turret records its
  barrel tip with `mounts={"muzzle": ...}`. Godot's `RtsUnit` and the Canvas `Unit` look up those
  exact names.
* `.bake_cache.json` in the output folder makes bakes incremental. Delete it or use `--force` to
  re-bake everything.
* The tracer library is built once per sprite-chef version. If a bake fails with a compiler error
  after an update, run `python SC setup` again.
* Never hand-edit the baked PNGs. Change the model or settings and re-bake.
