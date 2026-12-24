"""Count pixels the predicate really covers: final images of an F read run against a DW read run.
Usage: python3 -B check/witness.py runs/<F run> runs/<DW run>. Counts visible pixels, not overdraw."""
import sys
from pathlib import Path
import numpy as np
a, b = (Path(x) for x in sys.argv[1:3]); names = sorted(p.name for p in a.glob('*.bgra'))
assert names and names == sorted(p.name for p in b.glob('*.bgra')), 'the two runs hold different frames'
print('frame,changed,changed_pct,exact_magenta')
for n in names:
    x, y = (np.fromfile(d / n, np.uint8).reshape(1081, 1536, 4)[..., :3] for d in (a, b)); c = (x != y).any(-1)
    print(f'{n},{c.sum()},{c.mean() * 100:.3f},{(y == (255, 0, 255)).all(-1).sum()}')
