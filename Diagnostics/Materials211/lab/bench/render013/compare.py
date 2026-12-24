"""Compare numbered PNGs or native duo_pulse BGRA frames in filename order.

If PNGs are present they take precedence over raw captures. Each folder's
duo_pulse profile.csv, when present, must match its frame IDs and times.
changed and gt8 count pixels whose largest absolute RGB channel difference
exceeds 0 and 8 respectively. max is the peak channel error, mae the mean
absolute error over all RGB samples (0..255). Alpha is ignored. The bounding
box covers all changed pixels, zero-based and inclusive from the top left.
An empty box means no RGB change.
"""

import argparse
import csv
from pathlib import Path
import re

import numpy as np
from PIL import Image


DUO_SIZE = (1536, 1081)
HEADER = ("file", "width", "height", "pixels", "changed", "max", "gt8", "mae",
          "x_min", "y_min", "x_max", "y_max")


def check_set(expected, actual, label):
    if expected != actual:
        raise ValueError(f"{label}: missing {sorted(expected - actual)}, "
                         f"unexpected {sorted(actual - expected)}")


def frames(folder):
    files = [p for p in folder.iterdir() if p.is_file()]
    images = [p for p in files if p.suffix.lower() == ".png"]
    if not images:
        images = [p for p in files if p.suffix.lower() == ".bgra"]
    if not images:
        raise ValueError(f"{folder}: no PNG or BGRA frames")
    stems = set()
    for path in images:
        if not re.fullmatch(r"[0-9]{2,}(?:-[0-9]{4,})?", path.stem):
            raise ValueError(f"{path}: expected NN or NN-MMMM frame number")
        if path.stem in stems:
            raise ValueError(f"{folder}: duplicate frame {path.stem}")
        stems.add(path.stem)

    profile = folder / "profile.csv"
    if profile.exists():
        expected = set()
        with profile.open(newline="", encoding="utf-8-sig") as stream:
            for row in csv.DictReader(stream):
                frame = f"{int(row['id']):02}-{int(row['ms']):04}"
                if frame in expected:
                    raise ValueError(f"{profile}: duplicate frame {frame}")
                expected.add(frame)
        check_set(expected, stems, profile)
    return {p.name for p in images}


def rgb(path):
    if path.suffix.lower() == ".bgra":
        w, h = DUO_SIZE
        data = path.read_bytes()
        if len(data) != w * h * 4:
            raise ValueError(f"{path}: expected {w}x{h} BGRA8, got {len(data)} bytes")
        return np.frombuffer(data, np.uint8).reshape(h, w, 4)[:, :, 2::-1]
    with Image.open(path, formats=["PNG"]) as image:
        if image.mode not in ("RGB", "RGBA") or image.n_frames != 1:
            raise ValueError(f"{path}: expected single-frame RGB or RGBA PNG")
        return np.asarray(image)[:, :, :3]


def compare(reference, candidate):
    a, b = rgb(reference), rgb(candidate)
    h, w = a.shape[:2]
    if a.shape != b.shape:
        raise ValueError(f"{candidate}: expected {w}x{h}, got {b.shape[1]}x{b.shape[0]}")
    error = np.abs(np.subtract(a, b, dtype=np.int16))
    peak = error.max(axis=2)
    changed = np.count_nonzero(peak)
    box = (None,) * 4
    if changed:
        xs = np.flatnonzero(peak.any(axis=0))
        ys = np.flatnonzero(peak.any(axis=1))
        box = (xs[0], ys[0], xs[-1], ys[-1])
    return (reference.name, w, h, w * h, changed, peak.max(),
            np.count_nonzero(peak > 8), error.mean(), *box)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        names = frames(args.reference)
        check_set(names, frames(args.candidate), args.candidate)
        if args.output.suffix.lower() != ".csv" or args.output.resolve() in {
            (directory / "profile.csv").resolve() for directory in (args.reference, args.candidate)
        }:
            raise ValueError("use an output CSV separate from the input profiles")
        rows = [compare(args.reference / name, args.candidate / name) for name in sorted(names)]
        with args.output.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(HEADER)
            writer.writerows(rows)
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
