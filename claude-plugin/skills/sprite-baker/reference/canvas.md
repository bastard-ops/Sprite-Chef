# Plain-JavaScript Canvas 2D games

For single-file HTML games that draw with `CanvasRenderingContext2D` and use no libraries. This
needs a sprite-chef version with `export-web` (`doctor` shows `export-web=True`).

## Export

Add to `bake.toml` (it runs after every bake), or run `python SC run export-web -c bake.toml`:

```toml
[web]
out = "web"
embed = true        # PNGs inlined as base64: the game works offline from file://
include_pos = true  # needed for hit marks, mud, used-up armour and recoil
demo = false        # true also writes demo.html, a working self-contained example
```

This writes `web/sprites.js` (`window.SPRITE_SHEETS = {name: {...meta, image, pos}}`) and
`web/spritebaker.js` (the helper). `--files` writes PNGs and paths instead. That needs an http
server, because browsers block reading pixels from `file://` images, and that turns the effects off.

## Keeping the game one file

Put the two scripts inline, **helper first**, before the game's own script:

```html
<script>/* contents of web/spritebaker.js */</script>
<script>/* contents of web/sprites.js */</script>
<script>/* game code */</script>
```

When the game is a single hand-written HTML file, don't paste megabytes of base64 into it by
hand. Mark the spot with `<!-- SPRITES -->` and add a tiny build script to the game:

```python
# build_html.py: python build_html.py game.src.html game.html
import sys, pathlib
src, dst = map(pathlib.Path, sys.argv[1:3])
web = pathlib.Path("web")
inline = "".join(f"<script>\n{(web / f).read_text()}\n</script>\n" for f in ("spritebaker.js", "sprites.js"))
dst.write_text(src.read_text().replace("<!-- SPRITES -->", inline))
```

During development, `<script src="web/spritebaker.js"></script><script src="web/sprites.js"></script>`
also works from `file://` with `embed = true`.

## API (`window.SpriteBaker`)

```js
const sheets = await SpriteBaker.load();           // {name: Sheet}; or load(defs, ["tank_hull"])
const s = sheets.crate;
s.frameIndex(angle)                                  // angle as Math.atan2(dy, dx) on a y-down canvas
s.draw(ctx, x, y, angle, scale = 1)                 // ground anchor lands at (x, y)
s.drawFrame(ctx, i, x, y, scale = 1)
s.mount("turret", i)                                 // [dx, dy] pixel offset baked for frame i
s.modelPointAt(i, localX, localY)                    // model point under a pixel, or null

const u = new SpriteBaker.Unit(sheets, {hull: "tank_hull", turret: "tank_turret", x, y, heading, scale});
u.heading = Math.atan2(vy, vx);  u.turretHeading = Math.atan2(ty - u.y, tx - u.x);
u.fire();                                            // recoil
u.hit(px, py)                                        // hit mark if (px, py) is on the unit; returns bool
u.hullFx.setMud(0.4);  u.hullFx.setPartSpent("era_3");
u.update(dt);  u.draw(ctx);
```

* `Unit` needs the hull to have a `turret` mount and the turret a `muzzle` mount.
* Turn off smoothing for crisp scaling: `ctx.imageSmoothingEnabled = false`.
* Draw in y order (painter's sort by the ground anchor `y`) so units overlap correctly.
* Effects are computed on the CPU from the position sheet and cached per unit, frame and
  effect state, so drawing stays one `drawImage` per layer. Wet hulls are Godot-only.
* Wrecks and variants are just other sheet names: `sheets.tank_wreck_burnt.draw(...)`.
* With `embed = true`, `sprites.js` grows by about 1.35x the PNG size. Bake at the `ppm` the game
  draws at instead of scaling down, and use fewer directions for props.
