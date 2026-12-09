# Godot 4.3 integration

## Setup

1. In `bake.toml`, set `godot_project` to the folder holding `project.godot`, and set `out` to a
   folder inside it. The baker then writes `.import` files: the colour sheet is lossless with
   mipmaps, and the position and normal sheets are lossless with no filtering or mipmaps,
   because they hold data.
2. `python SC install-godot <godot_dir> --config <bake.toml relative to godot_dir>`:
   * copies `addons/sprite_baker` from the installed sprite-chef,
   * enables it under `[editor_plugins]`,
   * sets `sprite_baker/python` to the baker venv's Python and `sprite_baker/config`.
3. In the editor: *Project > Tools > Sprite Baker: Bake changed sprites* (or *Re-bake all*). The
   file system is rescanned afterwards.

The addon is plain GDScript plus a canvas_item shader, so it works in the standard and the
.NET/mono builds. For a C# game, call the nodes from C# with `GetNode<Node2D>()` and `Call()`, or
mirror the small amount of logic. The frame maths is one line.

## Nodes

* **`SheetLayer`** (Node2D): draws one sheet.
  * `sheet_json`: the `.json` next to the PNG.
  * `heading` in radians, world angle, with 0 = right and clockwise (`Vector2.angle()`).
  * Frame = `posmod(round(heading / (TAU / N)), N)`.
  * `frame_index()`, `frame_rect(i)`, `model_point_at(local)`, `part_id(name)`.
  * Effects through `unit_damage.gdshader`: `add_damage(model_point, radius)`,
    `set_part_spent("era_3")`, `set_mud(height_m)`, `set_wet(amount)`,
    `set_recoil(part, dir, pixels)`.
* **`RtsUnit`** (Node2D): a hull `SheetLayer` plus an optional turret placed at the hull's baked
  mount offset.
  * `hull_sheet`, `turret_sheet`, `heading`, `turret_heading`, `recoil_pixels`.
  * `fire()` plays the recoil.
  * `hit(global_point, radius)` returns true and leaves a hit mark if the point lands on the unit.
  * The node itself never rotates. Set the headings instead.

```gdscript
var tank := RtsUnit.new()
tank.hull_sheet = "res://units/tank_hull.json"
tank.turret_sheet = "res://units/tank_turret.json"
add_child(tank)
tank.heading = velocity.angle()
tank.turret_heading = (target - tank.global_position).angle()
```

Wrecks and paint variants are other sheets: point a `SheetLayer` at `tank_wreck_burnt.json`.

## Animated character sheets

These have a row per direction and a column per frame, plus fps, loop and events in the JSON. Use an
`AnimatedSprite2D` with `SpriteFrames` built from the rows (one animation per anim and
direction), or a `Sprite2D` with `hframes`/`vframes` and `frame_coords = Vector2i(frame, dir)`.

## Gotchas

* Keep the generated `.import` settings. If Godot re-imports with filtering on, the position
  sheet's data breaks hit marks.
* The demo project in sprite-chef (`godot/demo/demo.tscn`) shows the tank in 8 headings plus
  wrecks. Read it when wiring a new unit type.
