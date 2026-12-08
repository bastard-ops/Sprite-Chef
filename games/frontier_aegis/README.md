# Frontier Aegis art

Baked sprite art for Frontier Aegis (the browser RTS), in the "clean sci-fi" look.

* `models/fa_auto.py` converts every model in the game (dumped by `tools/extract_models.js`
  into `models/fa_models.json`) into Sprite-Chef shapes, with materials picked by each
  colour's role in the team palette.
* `models/u_0hand_*.py`, `models/b_0hand_*.py` are hand-built replacements with more detail
  (trooper, APC, tank, scout car, harvester, Command hub).
* `bake_units.toml` (24 px/m) and `bake_buildings.toml` (12 px/m) share one camera
  (53 degrees, the game's battle camera) and one light.
* `export_web.py` packs the sheets as WebP plus `manifest.json`;
  `web/patch_game.py` turns the game page into the sprite version.

```
export PYTHONPATH=<repo>:$PWD/models
node tools/extract_models.js game.html models/fa_models.json    # after the game's models change
python3 -m spritebaker bake -c bake_units.toml
python3 -m spritebaker bake -c bake_buildings.toml
python3 export_web.py sprites/units,sprites/buildings out/sprites
python3 web/patch_game.py game.html out/sprites/manifest.json out/index.html
```

Sheets are named `<model>` for the Alliance and `<model>_<faction>` for enemies; a turret is
`<model>_turret[_<faction>]`. Anything without a sheet keeps its mesh, as do heroes, the codex,
interiors and build ghosts.
