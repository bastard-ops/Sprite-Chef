"""Contact sheet of baked sprite sheets: one row per sheet, a few headings each, on a ground colour.

    python contact_sheet.py OUT_DIR preview.png [--names a b] [--headings 8] [--scale 2] [--ground #6f6a55]

Run it with the baker's venv Python (it needs Pillow), or through `sprite_chef.py preview`.
Animated sheets (one row per direction, one column per frame) show the first frame of each row.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw


def frames(meta: dict, sheet: Image.Image, count: int) -> list[Image.Image]:
    w, h = meta["frame_size"]
    cols = meta.get("columns") or sheet.width // w
    rows_img = sheet.height // h
    if "directions" in meta and rows_img * cols >= meta["directions"] and "fps" not in meta:
        n = meta["directions"]
        picks = sorted({round(k * n / count) % n for k in range(count)})
        cells = [divmod(i, cols) for i in picks]
    else:  # animation sheet: a row per direction
        picks = sorted({round(k * rows_img / count) % rows_img for k in range(count)})
        cells = [(r, 0) for r in picks]
    return [sheet.crop((c * w, r * h, (c + 1) * w, (r + 1) * h)) for r, c in cells]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir")
    ap.add_argument("png")
    ap.add_argument("--names", nargs="*")
    ap.add_argument("--headings", type=int, default=8)
    ap.add_argument("--scale", type=int, default=2)
    ap.add_argument("--ground", default="#6f6a55")
    a = ap.parse_args(argv)
    src = Path(a.out_dir)
    rows = []
    for js in sorted(src.glob("*.json")):
        name = js.stem
        png = src / f"{name}.png"
        if not png.exists() or (a.names and name not in a.names):
            continue
        try:
            meta = json.loads(js.read_text())
            fr = frames(meta, Image.open(png).convert("RGBA"), a.headings)
        except (KeyError, ValueError, TypeError):
            continue
        rows.append((name, fr))
    if not rows:
        raise SystemExit(f"no baked sheets in {src}")
    pad, label = 6, 14
    cw = max(f.width for _, fr in rows for f in fr)
    W = pad + max(len(fr) for _, fr in rows) * (cw + pad)
    H = pad + sum(label + max(f.height for f in fr) + pad for _, fr in rows)
    img = Image.new("RGBA", (W, H), a.ground)
    d = ImageDraw.Draw(img)
    y = pad
    for name, fr in rows:
        d.text((pad, y), name, fill="#ffffff")
        y += label
        x = pad
        for f in fr:
            img.alpha_composite(f, (x + (cw - f.width) // 2, y))
            x += cw + pad
        y += max(f.height for f in fr) + pad
    if a.scale > 1:
        img = img.resize((W * a.scale, H * a.scale), Image.NEAREST)
    img.convert("RGB").save(a.png)
    print(f"wrote {a.png} ({len(rows)} sheets)")


if __name__ == "__main__":
    main()
