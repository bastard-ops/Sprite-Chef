# Model API

Everything comes from `spritebaker`:

```python
from spritebaker import (Mat, Model, Weather, asset, rot,
                         F_NO_CAMERA, F_NO_SHADOW, F_GROUND_SHADOW_ONLY, F_EMISSIVE)
```

The installed source is the final word. `python SC doctor` prints where it is. Read
`spritebaker/model.py` for the shapes, `examples/tank.py` for a full 600-shape model with a turret,
variants and wrecks, and `csrc/tracer.c` (search for the pattern name) for what a pattern's
`params` do.

## Space

* Units are metres. **+x is the nose (forward), +y is left, +z is up.** The ground is z = 0.
* `m.anchor` is the model point that sits at the frame centre and the sprite's ground anchor.
  The default is the origin, so centre the footprint on (0, 0).
* Rotations come from `rot(yaw, pitch, roll)` in **degrees**: yaw about z, pitch about y,
  roll about x.

## Building a model

```python
m = Model("watchtower")
with m.at((0, 0, 3.0), rot(yaw=45)):     # transform stack; nests
    m.box((2, 2, 0.2), wood)               # placed relative to the current transform
with m.mirrored("y"):                      # also adds a copy mirrored across y = 0
    m.box(...)
with m.part("roof"):                       # names a part (shows in the position sheet's alpha)
    m.wedge(...)
```

Solids (all take `mat`, `pos=(x,y,z)`, `rotation=None`, `flags=0` unless noted):

| Call | Shape |
|---|---|
| `box(size, mat, pos)` | box centred on `pos`, `size=(sx, sy, sz)` |
| `wedge(length, width, h_back, h_front, mat, pos)` | box with a sloped top; base at the local z = 0 |
| `extrude(profile, depth, mat, pos, axis="y")` | convex 2D `(x, z)` profile extruded along `axis` |
| `prism(radius, length, mat, sides=16, axis="y", pos)` | cylinder as an n-sided prism |
| `frustum(r0, r1, length, mat, sides=16, axis="z", pos)` | cone or truncated cone |
| `convex(points, mat, pos)` | convex hull of any 3D points (sloped armour, roofs, hulls) |
| `capsule(a, b, radius, mat)` | rounded rod between two points (barrels, rails, limbs, pipes) |
| `ellipsoid(radii, mat, pos)` / `sphere(r, mat, pos)` | domes, heads, foliage, rocks |
| `track(length, radius, width, mat, pos)` | tank track loop with links |
| `merge(other_model, pos, rotation, flags=None, parts=None)` | copy another model in |

Every shape must be convex, so build concave things (an L-shaped building, a hollow box) from
several convex pieces. Overlapping solids are fine: the tracer takes the nearest hit.

Flags:

* `F_NO_CAMERA`: invisible, but still casts a shadow.
* `F_NO_SHADOW`: visible, but casts no shadow.
* `F_GROUND_SHADOW_ONLY`: shadows only the ground, not the model.
* `F_EMISSIVE`: drawn unlit and unweathered, for fire, lamps, muzzle flashes and screens.
  Brightness is `1 + 4 * mat.spec`.

The tank merges its turret into the hull with `F_NO_CAMERA | F_GROUND_SHADOW_ONLY`, so the hull
sheet carries the turret's ground shadow.

## Materials

```python
Mat(pattern="solid", colors=("#808080",), scale=1.0, spec=0.15, rough=0.6, wear=1.0,
    params=(0, 0, 0, 0), space=None)
```

* `colors`: up to 5, as `"#rrggbb"`, 0-255 tuples or 0-1 floats (sRGB). The pattern decides
  what each colour is for. Usually the first is the base and the rest are accents or dark lines.
* `scale`: pattern size in metres per repeat.
* `spec` / `rough`: specular strength and roughness (glass: `spec=1.5, rough=0.05`).
* `wear`: edge-wear multiplier (0 for rubber, cloth and glass).
* `space`: `"model"` makes the pattern flow across parts (camo does this by default) and
  `"local"` keeps it fixed to each shape.
* `mat.with_(colors=[...])` gives a copy with changes.

The patterns (`python SC run patterns` lists them):

* **Camo**: `camo_blotch camo_digital camo_splinter camo_tiger camo_ambush camo_brush`
* **Metal**: `metal_plates riveted tread_plate corrugated chipped_paint rust grime grate vents hex`
* **Vehicle**: `track_links road_wheel tyre rubber glass`
* **Building**: `brick stone_block cobble roof_tile slate planks wood_grain concrete plaster windows marble moss_stone cracked sandbag thatch`
* **Nature**: `bark leaves grass sand scales`
* **Cloth**: `canvas netting`
* **Generic**: `solid noise checker stripes hazard dots gradient crate`

## Registering assets

```python
@asset(name, directions=32, ground=True, weather=None, mounts=None, variants=None, seed=7, **args)
def build(**args) -> Model: ...
```

* `directions`: 32 suits smooth-turning vehicles, 16 suits wrecks and infantry, 8 suits
  buildings that turn little, and 1 suits static props.
* `ground=False` is for parts drawn on top of another sprite, such as turrets. It skips the
  ground shadow.
* `weather=Weather(dirt, dirt_height, edge_wear, snow, burn, rain, wet, dirt_color, snow_color)`
  overrides the project default.
* `mounts={"turret": (x, y, z)}` records each frame's pixel offset of that model point in the
  JSON (`mounts.turret[i]`). Use it to place a turret, a muzzle flash, a rider or smoke.
* `variants={"winter": {"args": {...}, "weather": Weather(snow=0.5), "directions": 16}}` also
  registers `<name>_winter`.
* Extra keyword args are passed to the build function.
* `asset(...)` can also be called as a plain function in a loop to register a family (see the
  tank's wrecks).

## Turrets

A turret is its own asset (`ground=False`) whose `m.anchor` is the turret ring point. The hull
asset declares `mounts={"turret": ring_point}`. In the game, draw the turret sheet at
`hull_pos + hull.mounts.turret[hull_frame]`. Give the turret `mounts={"muzzle": muzzle_point}`
for recoil and muzzle flashes.

Use exactly these mount names, `turret` on the hull and `muzzle` on the turret. Godot's
`RtsUnit` and the Canvas `SpriteBaker.Unit` look them up by name. Any other mount names (`crane`,
`exhaust`, ...) are free for game code to read from the JSON.

## Wrecks

`model.wrecked(kind, seed=1, remove_parts=(), rigid=(), throw=None)` with `kind` set to
`"burnt"`, `"blown"` or `"tracks_off"`. It breaks the model into rigid parts that settle on the
ground. Bake it with `Weather(burn=0.85)`.

## Animated characters

Animated characters need a sprite-chef version that has `spritebaker/anim.py` (`doctor` shows
`animated characters=True`). They use `spritebaker.rig` (a humanoid `Pose` with IK hands and
feet) and `spritebaker.anim.bake_character(name, build, {"walk": Anim(poses, fps, loop,
events)}, out_dir, directions=8, cam=Camera(ppm=44))`. That writes one sheet per animation,
with a row per direction and a column per frame. `examples/archers.py` in that version is the
full reference. Characters are baked from a script, not from `bake.toml`. Run them with the
venv's Python.

## Style tips

* Detail beats size: hatches, bolts, tools, lights, cables and stowage read well even at 14 px/m.
* Give each faction 3-5 colours and reuse the same `Mat` objects across its units.
* Bevel big boxes with `convex` or `wedge` so the light catches the edges.
* Thin rods under about 0.03 m vanish at low ppm. Thicken them or leave them out.
