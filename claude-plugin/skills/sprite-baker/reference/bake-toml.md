# bake.toml reference

One file per game. Every path is relative to the file. Unknown keys are errors.

```toml
[project]
models = ["models/*.py"]      # globs of model files (recursive ** works)
out = "sprites"               # where sheets go
godot_project = "."           # folder with project.godot: write .import files (omit if not Godot)
columns = 8                   # frames per sheet row
# procs = 4                   # render processes (default: all cores)

[camera]
ppm = 14                      # pixels per metre: keep it the same for every asset in a game
elevation = 38                # camera angle above the ground in degrees (30 = classic 2:1 iso)
margin_px = 2
screen_facing = false         # true: frame i points i*360/N degrees ON SCREEN (use for 2:1 iso games
                              # that pick frames from the on-screen heading)

[light]
sun_azimuth = 150             # 0 = from screen right, 90 = from screen top
sun_elevation = 48
sun_intensity = 2.3
sky_intensity = 0.75
bounce_intensity = 0.35
sun_softness = 0.06
shadow_opacity = 0.6
# sun_color / sky_color / bounce_color = [r, g, b] (0-1)

[quality]
supersample = 4               # 4x4 samples per pixel (--quick uses 2, 1, 1)
shadow_rays = 2
ao_rays = 3
ao_distance = 0.9

[grade]                       # shared post grade, so every unit sits together
exposure = 1.0
contrast = 1.06
saturation = 0.95
sharpen = 0.45
edge_sharpen = 1.2
depth_outline = 0.35          # dark outline on depth steps (0 = off)
# lift / gamma / gain = [r, g, b]

[weather]                     # default for assets that don't set their own
dirt = 0.5
dirt_height = 0.7
edge_wear = 0.35
rain = 0.25
snow = 0.0
burn = 0.0
wet = 0.0

[web]                         # plain-JS Canvas export after every bake (needs export-web)
out = "web"
embed = true                  # images as base64 inside sprites.js: works from file://
include_pos = true            # position sheets: hit marks, mud, used-up armour, recoil
demo = false                  # also write demo.html
# global_name = "SPRITE_SHEETS"
```

## Outputs per asset

| File | What |
|---|---|
| `<name>.png` | colour sheet, `columns` frames per row |
| `<name>_pos.png` | RGB = model-space position in `pos_bounds`, A = part id + 1 |
| `<name>_nrm.png` | model-space normals |
| `<name>.json` | `directions`, `frame_size`, `columns`, `rows`, `anchor_px`, `ppm`, `elevation`, `pos_bounds`, `parts`, `mounts` |
| `.bake_cache.json` | hashes, so only changed assets re-bake |

## Picking a look

* **Classic RTS**: `ppm` 12-16, `elevation` 35-40, 32 directions.
* **2:1 isometric**: `elevation = 30` and `screen_facing = true`.
* **Close top-down**: `elevation` 55-65, `ppm` 20-30.
* **Character-scale RPG**: `ppm` 40-48, 8 directions.
* **Darker, grittier**: `contrast = 1.12`, `saturation = 0.85`, `dirt = 0.7`.
* **Toy-like**: `saturation = 1.1`, `depth_outline = 0.6`, `dirt = 0.1`, `edge_wear = 0.1`.

## Custom facings

`spritebaker.bake(model, out_dir, name, headings=[0, 45, 90, ...], cam=Camera(...))` bakes any
list of facings, for example a building at one exact angle or a game's N, NE, E... column order.
The angles are on screen when `screen_facing` is set. The sheet JSON records them as `facings`.
`bake.toml` assets always use even steps, so call `bake()` from a script for custom facings.
