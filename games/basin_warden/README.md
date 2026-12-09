# Basin Warden art

Bakes every sprite sheet and texture for the Basin Warden browser game (three.js, camera-facing
sprite quads) with Sprite-Chef, in the game's own atlas layout: one column per direction,
one row per animation frame, square cells, `span` = cell width in world units, `ay` = ground
point height as a fraction of the cell.

```
python build_units.py OUT gritty        # vehicles, walkers, boss, relay, pickups, props
python textures.py OUT gritty           # facades (+ emissive), roof, rubble, ground, signs, sky, effects
python build_infantry.py OUT gritty     # robot infantry, soldiers, gangsters, rioters, civilians
python build_infantry_viewer.py OUT viewer.html
```

* `bw.py`: rendering into cells. Cells grow until nothing is clipped (shadows included), so
  `span`/`ay` are written per sheet into `units_atlas.json` / `inf_atlas.json`.
  Direction column c faces game angle c*360/dirs (Math.atan2(dx, dz): 0 = toward camera).
* Looks: `gritty` (worn paint, dirt, rust) and `clean` (glossy panels).
* Infantry rows: idle 1, walk 8, act 2, die 4 (`ANIMS` in `infantry.py`).
