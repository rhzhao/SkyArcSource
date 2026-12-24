"""Grade the Studio inlet against remaining foundations and access streets."""
import csv
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter, distance_transform_edt


def grade(h, src, key):
    # Only modify painted posts. Keep the deep channel, round off brush
    # discontinuities on the banks, and feather to the dry street levels.
    sl = np.s_[1536-162:1536-55, 1536+30:1536+105]
    mask = np.zeros(src.shape, bool)
    mask.flat[key] = True
    orig = src[sl].astype(float)
    patch = h[sl]
    z, x = np.mgrid[-162:-55, 30:105] * 16.
    protected = np.zeros_like(x, bool)
    for line in Path('fixtures/world/peninsula.txt').read_text().splitlines():
        points = np.array(line.split()[1:], float).reshape(-1, 2)
        for a, b in zip(points, points[1:]):
            dx, dz = b-a
            t = np.clip(((x-a[0])*dx+(z-a[1])*dz)/(dx*dx+dz*dz), 0, 1)
            protected |= np.hypot(x-a[0]-t*dx, z-a[1]-t*dz) < 24.
    directory = Path('graphics/src/world/district')
    with (directory/'studio06.csv').open() as f:
        removed = {r['site'] for r in csv.DictReader(f)}
    with (directory/'studio06-sites.csv').open() as f:
        for r in csv.DictReader(f):
            if r['building'] in removed:
                continue
            a, b, c, d = [float(r[k]) for k in ('min_x', 'max_x', 'min_z', 'max_z')]
            if b < 580 or a > 1550 or d < -2550 or c > -940:
                continue
            protected |= (x >= a-24) & (x <= b+24) & (z >= c-24) & (z <= d+24)
    # A broad transition also protects the paths from porches to the road.
    d = distance_transform_edt(~protected)*16.
    t = np.clip(d/68., 0, 1)
    shore = gaussian_filter(np.maximum(patch, -38), 1.55)
    shore = np.minimum(shore, orig)
    deep = np.clip((-shore-12)/26., 0, 1)
    bed = shore + deep*deep*(3-2*deep)*(gaussian_filter(patch, 1.2)-shore)
    blend = orig+(bed-orig)*t*t*(3-2*t)
    used = mask[sl] & (x>=640) & (x<=1536) & (z>=-2432) & (z<=-1008)
    patch[used] = blend[used]
    return int(used.sum())
