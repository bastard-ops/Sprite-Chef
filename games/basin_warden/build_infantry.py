"""Bake the infantry roster into game-layout sheets. python build_infantry.py OUT_DIR [look]"""
import json, sys, time
from pathlib import Path
import bw, infantry as I


def build(out, look="gritty"):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    atlas = {}
    for who, armed in I.ROSTER:
        name = f"inf_{who}_{'armed' if armed else 'unarmed'}"
        t = time.time()
        f = I.build_fn(who, armed)
        models = [f(p) for p in I.poses(who, armed)]
        cells, px, span, ay = bw.render_cells(models, 96, 3.2, 0.2, [i * 22.5 for i in range(16)], bw.LOOKS[look], scale=1)
        bw.save(bw.sheet(cells), out / f"{name}.png")
        atlas[name] = {"file": f"{name}.png", "span": round(span, 3), "cell": px, "ay": round(ay, 4), "dirs": 16,
                       "frames": len(models), "anims": I.ANIMS, "weapon": I.WEAPON[who] if armed else None}
        print(f"{name}: cell {px} in {time.time() - t:.1f}s", flush=True)
    return atlas


if __name__ == "__main__":
    out = Path(sys.argv[1])
    a = build(out, sys.argv[2] if len(sys.argv) > 2 else "gritty")
    (out / "inf_atlas.json").write_text(json.dumps(a, indent=1))
