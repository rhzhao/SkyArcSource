"""LIGHT09 evidence: one dyn_light_rebuild output folder to PNG.

python3 -I topng.py <SKYARC_LIGHT_OUT> <new folder>

Writes <scene>-<i>-<shot>.png (colour and mirror) for every saved BGRA
frame, diff-<scene>-<shot>.png against A (changed pixels magenta over a dimmed
A), and lights-<shot>.png for lit towers against the dark towers T0 (the
lights-only change). Needs NumPy and Pillow. Refuses an existing destination.
"""
import csv
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def load(path, w, h):
    a = np.fromfile(path, dtype=np.uint8)
    assert a.size == w * h * 4, (path, a.size)
    return a.reshape(h, w, 4)[:, :, [2, 1, 0]]


def mark(base, img, path):
    changed = np.any(img != base, axis=2)
    out = (base * 0.45).astype(np.uint8)
    out[changed] = (255, 0, 255)
    Image.fromarray(out).save(path)
    return int(changed.sum())


def main(src, dst):
    src, dst = Path(src), Path(dst)
    dst.mkdir(parents=True, exist_ok=False)
    dims = {r["kind"]: (int(r["w"]), int(r["h"])) for r in csv.DictReader(open(src / "dims.csv"))}
    frames = {}
    for p in sorted(src.glob("*.bgra")):
        if p.name.startswith("mismatch-"):
            kind = "mirror" if p.stem.endswith("-mirror") else "color"
            Image.fromarray(load(p, *dims[kind])).save(dst / f"{p.stem}.png")
            continue
        kind = "mirror" if p.stem.endswith("-mirror") else "color"
        img = load(p, *dims[kind])
        Image.fromarray(img).save(dst / f"{p.stem}.png")
        stem = p.stem[: -len("-mirror")] if kind == "mirror" else p.stem
        scene, _, shot = stem.split("-", 2)
        frames[(scene, shot, kind)] = img
    towers = None
    summary = src / "summary.csv"
    if summary.exists():
        for r in csv.DictReader(open(summary)):
            if r["case"] == "lit-towers":
                towers = r["scene"]
    log = []
    for (scene, shot, kind), img in sorted(frames.items()):
        if scene == "A":
            continue
        base = frames.get(("A", shot, kind))
        if base is not None:
            n = mark(base, img, dst / f"diff-{scene}-{shot}-{kind}.png")
            log.append(f"{scene} {shot} {kind}: {n} px vs A")
        if scene == towers:
            dark = frames.get(("T0", shot, kind))
            if dark is not None:
                n = mark(dark, img, dst / f"lights-{shot}-{kind}.png")
                log.append(f"lights-only {shot} {kind}: {n} px vs T0")
    (dst / "diff.txt").write_text("\n".join(log) + "\n")
    print("\n".join(log))


if __name__ == "__main__":
    main(*sys.argv[1:3])
