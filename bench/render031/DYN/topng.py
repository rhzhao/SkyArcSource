"""DYN evidence: convert one dyn_world_rebuild output folder to PNG.

python3 -I topng.py <SKYARC_DYN_OUT> <new empty folder>

Writes <scene>-<shot>.png for every saved BGRA frame and, for each edited
scene, diff-<scene>-<shot>.png against A (changed pixels in magenta over a
dimmed A). Needs NumPy and Pillow. Refuses an existing destination.
"""
import csv
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def load(path, w, h):
    a = np.fromfile(path, dtype=np.uint8)
    assert a.size == w * h * 4, (path, a.size)
    return a.reshape(h, w, 4)[:, :, [2, 1, 0]]  # BGRA -> RGB


def main(src, dst):
    src, dst = Path(src), Path(dst)
    dst.mkdir(parents=False, exist_ok=False)
    dims = {r["kind"]: (int(r["w"]), int(r["h"])) for r in csv.DictReader(open(src / "dims.csv"))}
    frames = {}
    for p in sorted(src.glob("*.bgra")):
        kind = "mirror" if p.stem.endswith("-mirror") else "color"
        img = load(p, *dims[kind])
        Image.fromarray(img).save(dst / f"{p.stem}.png")
        if kind == "color":
            scene, shot = p.stem.split("-", 1)
            frames[(scene, shot)] = img
    for (scene, shot), img in frames.items():
        base = frames.get(("A", shot))
        if scene == "A" or base is None:
            continue
        changed = np.any(img != base, axis=2)
        out = (base * 0.45).astype(np.uint8)
        out[changed] = (255, 0, 255)
        Image.fromarray(out).save(dst / f"diff-{scene}-{shot}.png")
        print(f"{scene} {shot}: {int(changed.sum())} px changed")


if __name__ == "__main__":
    main(*sys.argv[1:3])
