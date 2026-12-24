"""L12 · chosen-view evidence sheets from one dyn_lamp_rebuild output folder.

python3 -B evidence.py <SKYARC_LAMP_OUT> <new folder>

For every case (P1..P5) writes <scene>-<case>.png: rows night and dusk of the
chosen view, columns A | case | changed pixels (magenta over dimmed A). Night
rows are also shown x4 brighter so lamp light is readable. relight-vs-off.png
compares the two light-only cases. Needs NumPy and Pillow. Refuses an existing
destination.
"""
import csv
import sys
from pathlib import Path

import numpy as np
from PIL import Image

# name -> (night shot, dusk shot); must match L12_VIEWS in dyn_world.rs.
VIEWS = {"dome-night": (2, 0), "lake-night": (9, 8), "east-night": (12, 10)}
NAMES = {2: "dome-night", 0: "dome-dusk", 9: "lake-night", 8: "lake-dusk", 12: "east-night", 10: "east-dusk"}


def load(src, scene, i, w, h):
    p = src / f"{scene}-{i:02d}-{NAMES[i]}.bgra"
    a = np.fromfile(p, dtype=np.uint8)
    assert a.size == w * h * 4, (p, a.size)
    return a.reshape(h, w, 4)[:, :, [2, 1, 0]]


def crop_box(a, b, w, h, pad=96):
    changed = np.any(a != b, axis=2)
    if not changed.any():
        return 0, 0, w, h, 0
    ys, xs = np.nonzero(changed)
    x0, y0 = max(0, xs.min() - pad), max(0, ys.min() - pad)
    x1, y1 = min(w, xs.max() + pad), min(h, ys.max() + pad)
    return x0, y0, x1, y1, int(changed.sum())


def tile(a, b, box, gain):
    x0, y0, x1, y1, _ = box
    a, b = a[y0:y1, x0:x1], b[y0:y1, x0:x1]
    changed = np.any(a != b, axis=2)
    m = (a * 0.45).astype(np.uint8)
    m[changed] = (255, 0, 255)
    bright = lambda x: np.clip(x.astype(np.float32) * gain, 0, 255).astype(np.uint8)
    return np.concatenate([bright(a), bright(b), m], axis=1)


def sheet(rows, path):
    width = max(r.shape[1] for r in rows)
    pad = [np.pad(r, ((0, 8), (0, width - r.shape[1]), (0, 0))) for r in rows]
    Image.fromarray(np.concatenate(pad, axis=0)).save(path)


def main(src, dst):
    src, dst = Path(src), Path(dst)
    dst.mkdir(parents=True, exist_ok=False)
    dims = {r["kind"]: (int(r["w"]), int(r["h"])) for r in csv.DictReader(open(src / "dims.csv"))}
    w, h = dims["color"]
    summary = list(csv.DictReader(open(src / "summary.csv")))
    lines = []
    for r in summary:
        night, dusk = VIEWS[r["view"]]
        rows = []
        for i, gain in ((night, 4.0), (dusk, 1.0)):
            a, b = load(src, "A", i, w, h), load(src, r["scene"], i, w, h)
            box = crop_box(a, b, w, h)
            rows.append(tile(a, b, box, gain))
            lines.append(f'{r["scene"]},{r["case"]},{NAMES[i]},{box[4]},{box[0]};{box[1]};{box[2]};{box[3]}')
        sheet(rows, dst / f'{r["scene"]}-{r["case"]}.png')
    off = next((r for r in summary if r["case"] == "lamp-off"), None)
    re = next((r for r in summary if r["case"] == "lamp-relight"), None)
    if off and re:
        night = VIEWS[off["view"]][0]
        a, b = load(src, off["scene"], night, w, h), load(src, re["scene"], night, w, h)
        box = crop_box(a, b, w, h)
        sheet([tile(a, b, box, 4.0)], dst / "relight-vs-off.png")
        lines.append(f'{off["scene"]}>{re["scene"]},relight-vs-off,{NAMES[night]},{box[4]},{box[0]};{box[1]};{box[2]};{box[3]}')
    (dst / "index.csv").write_text("scene,case,shot,changed_px,crop\n" + "\n".join(lines) + "\n")
    print(f"{len(summary)} sheets -> {dst}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
