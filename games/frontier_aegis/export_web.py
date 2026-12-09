"""Pack baked sheets for the browser game.

  python export_web.py [sprites_dir[,more_dirs]] [out_dir]

Writes <out>/<name>.webp (colour only, repacked to at most 4096 px wide) and
<out>/manifest.json with, per sheet: directions, frame size, columns, anchor
(pixels), metres per pixel and mount points in game (Three.js) model space.

Baker space is x forward, y left, z up. The game's models face +z with y up,
so baker (x, y, z) -> game (y, z, x).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from PIL import Image

MAX_W = 4096


def main(src="sprites", out="web/sprites", quality=88):
    srcs, out = [Path(x) for x in src.split(",")], Path(out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = {}
    total = 0
    for jf in sorted(f for d in srcs for f in d.glob("*.json")):
        src = jf.parent
        if jf.name.startswith("."):
            continue
        meta = json.loads(jf.read_text())
        name = meta["name"]
        w, h = meta["frame_size"]
        n, cols0 = meta["directions"], meta["columns"]
        sheet = Image.open(src / f"{name}.png").convert("RGBA")
        frames = []
        for i in range(n):
            r, c = divmod(i, cols0)
            frames.append(sheet.crop((c * w, r * h, c * w + w, r * h + h)))
        cols = max(1, min(n, 8, MAX_W // w))
        rows = math.ceil(n / cols)
        packed = Image.new("RGBA", (cols * w, rows * h), (0, 0, 0, 0))
        for i, f in enumerate(frames):
            r, c = divmod(i, cols)
            packed.paste(f, (c * w, r * h))
        dst = out / f"{name}.webp"
        packed.save(dst, "WEBP", quality=quality, alpha_quality=90, method=6)
        total += dst.stat().st_size
        mounts = {}
        # the json only has per-frame pixel offsets; recover the 3D point from the model file's
        # mounts if present (written by bake via Model.mounts) - stored in meta under mounts3d
        for k, p in (meta.get("mounts3d") or {}).items():
            x, y, z = p
            mounts[k] = [y, z, x]
        manifest[name] = {
            "n": n, "w": w, "h": h, "cols": cols,
            "ax": meta["anchor_px"][0], "ay": meta["anchor_px"][1],
            "mpp": 1 / meta["ppm"],
            "mounts": mounts,
        }
    # monsters are baked in one palette; every faction uses that sheet
    sys.path.insert(0, str(Path(__file__).with_name("models")))
    try:
        from fa_auto import MONSTER
    except Exception:
        MONSTER = {}
    manifest["_alias"] = {f"{k}{t}": f"{k}{t}_{pal}" for k, pal in MONSTER.items() for t in ("", "_turret")
                          if f"{k}{t}_{pal}" in manifest}
    (out / "manifest.json").write_text(json.dumps(manifest, separators=(",", ":")))
    print(f"{len(manifest) - 1} sheets, {total / 1e6:.1f} MB webp -> {out}")


if __name__ == "__main__":
    main(*sys.argv[1:])
