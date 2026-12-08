# Sprite baker

Offline sprite baker for RTS-style games. Models are written in Python as lists of
analytic solids, ray traced by a small C library (called in-process through ctypes),
post-processed, and packed into direction sheets. The game only draws flat sprites.

```
python examples/tank.py out/tank      # hull + turret (32 dirs), winter paint, 3 wrecks (16 dirs)
python examples/preview.py out/tank out/preview.png
```

Needs Python 3.10+, numpy, Pillow and a C compiler. The library builds itself on first
import (`spritebaker/_tracer.so|.dylib|.dll`). It tries `CC` if set, then on Windows MSVC
`cl` (run from a Visual Studio "Developer Command Prompt"), then `gcc` / `clang`
(MSYS2 MinGW or LLVM both work).

Godot: the demo targets Godot 4.3 or later, including the .NET/mono builds. The addon is
plain GDScript and a canvas_item shader, so no C# is needed.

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
