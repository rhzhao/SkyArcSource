"""Verify the numbered release capture against the previous full-quality phone reference."""
import csv
import hashlib
from pathlib import Path
import sys

import numpy as np
from series import read


def verify(folder, reference):
    ids = [f"{i:02d}" for i in range(1, 57)]
    for path in (folder, reference):
        if sorted(p.stem for p in path.glob("*.png")) != ids:
            raise ValueError(f"{path} requires all 56 numbered images")
    with (folder / "flight.csv").open() as source:
        frames = list(csv.DictReader(source))
    if [r["id"] for r in frames] != ids:
        raise ValueError("Unexpected capture order")
    with (folder.parent / "pixels.csv").open("w", newline="") as out:
        w = csv.writer(out)
        w.writerow(("id", "changed", "gt8", "max", "reference_sha256", "release_sha256"))
        for shot in ids:
            a, b = [p / (shot + ".png") for p in (reference, folder)]
            ha, hb = [hashlib.sha256(p.read_bytes()).hexdigest() for p in (a, b)]
            stats = (0, 0, 0)
            if ha != hb:
                delta = np.abs(read(b) - read(a)).max(axis=2)
                stats = (np.count_nonzero(delta), np.count_nonzero(delta > 8), delta.max())
                print(shot, *stats)
            w.writerow((shot, *stats, ha, hb))


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
