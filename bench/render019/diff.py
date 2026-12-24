"""Compare packed BGRA8 captures from review.rs before MetalFX.

Each single-character arm directory contains NN-FFFF.bgra frames. A and Z
are independent renders of exactly the same poses. A candidate may cover a
subset. Emit one row per non-A frame (including Z vs A), in numeric frame
order, then arm order. changed, peak, gt8 and box are relative to A. outside
counts pixels with any channel beyond that channel's closed A/Z interval.
outside_peak and outside_gt8 use the distance to the nearest interval edge.
Boxes are inclusive x0,y0,x1,y1 in zero-based image coordinates, empty for
a match. The envelope is a diagnostic, not a claim of visual equivalence.
"""
import argparse
import csv
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

import numpy as np

WIDTH, HEIGHT = 1536, 1081
SIZE = WIDTH * HEIGHT * 4


def inventory(folder):
    arms, sources = {}, {}
    for directory in sorted(folder.iterdir()):
        arm = directory.name
        if not directory.is_dir() or not re.fullmatch(r"[A-Za-z0-9]", arm):
            continue
        frames = arms[arm] = {}
        for path in sorted(directory.iterdir()):
            if path.name.startswith(".") or path.suffix.lower() != ".bgra":
                continue
            match = re.fullmatch(r"([0-9]+)-([0-9]+)\.bgra", path.name)
            if not match or not path.is_file():
                raise ValueError(f"Invalid capture path {path}")
            key = tuple(map(int, match.groups()))
            if key in frames:
                raise ValueError(f"Duplicate frame {path} and {frames[key][0]}")
            stat = path.stat()
            if stat.st_size != SIZE:
                raise ValueError(f"{path} has {stat.st_size} bytes, expected {SIZE}")
            identity = stat.st_dev, stat.st_ino
            if identity in sources:
                raise ValueError(f"Reused input file {path} and {sources[identity]}")
            sources[identity] = path
            frames[key] = path, identity, stat.st_mtime_ns
        if not frames:
            raise ValueError(f"No captures in {directory}")
        for (shot, frame), (path, _, _) in frames.items():
            if not shot or path.name != f"{shot:02}-{frame:04}.bgra":
                raise ValueError(f"Expected NN-FFFF.bgra naming for {path}")
    if not {"A", "Z"} <= arms.keys():
        raise ValueError("Both baseline directories A and Z are required")
    required = set().union(*arms.values())
    for arm in ("A", "Z"):
        missing = sorted(required - arms[arm].keys())
        if missing:
            raise ValueError(f"Missing frame(s) in {arm}: {missing}")
    return arms


def load(record):
    path = record[0]
    data = np.fromfile(path, dtype=np.uint8)
    if data.size != SIZE:
        raise ValueError(f"Capture size changed while reading {path}")
    return data.reshape(-1, 4)


def box(indices):
    if not indices.size:
        return ""
    y, x = np.divmod(indices, WIDTH)
    return f"{x.min()},{y.min()},{x.max()},{y.max()}"


def measure(a, z, b):
    # Exact equality of all four bytes is a fast path, including alpha.
    # Only changed pixels can be outside. Widen before any subtraction.
    idx = np.flatnonzero(a.view(np.uint32) != b.view(np.uint32))
    ref, repeat, test = a[idx], z[idx], b[idx].astype(np.int16)
    delta = np.abs(test - ref)
    excess = np.maximum(np.minimum(ref, repeat) - test, test - np.maximum(ref, repeat))
    pixel = delta.max(axis=1)
    over = excess.max(axis=1)
    outside = idx[over > 0]
    return dict(changed=idx.size, peak=pixel.max(initial=0),
                gt8=np.count_nonzero(pixel > 8), outside=outside.size, box=box(idx),
                outside_peak=over.max(initial=0), outside_gt8=np.count_nonzero(over > 8),
                outside_box=box(outside), rgb_changed=np.count_nonzero(delta[:, :3].any(axis=1)),
                alpha_changed=np.count_nonzero(delta[:, 3]))


def compare(folder):
    arms = inventory(folder)
    rows = []
    for key in sorted(arms["A"]):
        a, z = (load(arms[arm][key]) for arm in ("A", "Z"))
        for arm, frames in arms.items():
            if arm != "A" and key in frames:
                b = z if arm == "Z" else load(frames[key])
                rows.append(dict(arm=arm, file=frames[key][0].name, **measure(a, z, b)))
    if arms != inventory(folder):
        raise ValueError("Capture set changed during comparison")
    # Publish only a complete table, including when replacing an earlier run.
    with NamedTemporaryFile("w", dir=folder, newline="", delete=False) as out:
        writer = csv.DictWriter(out, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    target = folder / "diff.csv"
    Path(out.name).replace(target)
    print(f"{len(rows)} comparisons including {len(arms['Z'])} repeats in {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    try:
        compare(parser.parse_args().folder)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
