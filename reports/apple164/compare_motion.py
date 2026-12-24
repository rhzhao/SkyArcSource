"""Compare matching raw BGRA samples, recorded separately from the speed runs."""
import csv
import hashlib
import sys
from pathlib import Path

import numpy as np


def compare(old, new, target):
    files = sorted(p.name for p in old.glob('*.bgra'))
    assert files and files == sorted(p.name for p in new.glob('*.bgra'))
    with target.open('w', newline='') as output:
        writer = csv.writer(output)
        writer.writerow(['view', 'frame', 'old_sha256', 'new_sha256', 'changed_pixels',
                         'rgb_mae', 'max_channel_delta', 'pixels_over_8'])
        for name in files:
            view, frame = Path(name).stem.split('-')
            a, b = ((folder / name).read_bytes() for folder in (old, new))
            assert len(a) == len(b) == 1536 * 960 * 4
            one, two = (np.frombuffer(buf, dtype=np.uint8).reshape(-1, 4) for buf in (a, b))
            delta = np.abs(one.astype(np.int16) - two)
            peak = delta.max(axis=1)
            writer.writerow([view, frame, hashlib.sha256(a).hexdigest(),
                             hashlib.sha256(b).hexdigest(), np.count_nonzero(peak),
                             delta[:, :3].mean(), int(peak.max()), np.count_nonzero(peak > 8)])


if __name__ == '__main__':
    compare(*map(Path, sys.argv[1:]))
