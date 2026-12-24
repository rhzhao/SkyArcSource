"""Where do the device VS-vs-A diffs fall? Edge statistic for attribution.
For every changed pixel, the A-image luminance gradient (max abs neighbour diff, 3x3)
is compared with the same statistic over all pixels in the city band of the frame.
Usage: python3 -B vs_edges.py A.bmp VS.bmp"""
import sys, json, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
import bmp

a, c = bmp.read(sys.argv[1]), bmp.read(sys.argv[2])
d = np.abs(a - c).max(2)
L = a.mean(2)
g = np.zeros_like(L)
for dy in (-1, 0, 1):
    for dx in (-1, 0, 1):
        g = np.maximum(g, np.abs(L - np.roll(np.roll(L, dy, 0), dx, 1)))
ch = d > 0
ys, xs = np.nonzero(ch)
band = np.zeros_like(ch)
band[ys.min():ys.max() + 1, xs.min():xs.max() + 1] = True
q = lambda v: [float(np.percentile(v, p)) for p in (25, 50, 75, 90)]
# Isolation: fraction of changed pixels with <= 2 changed neighbours (speckle vs area).
n = sum(np.roll(np.roll(ch, dy, 0), dx, 1).astype(int) for dy in (-1, 0, 1) for dx in (-1, 0, 1)) - ch
out = dict(changed=int(ch.sum()), over8=int((d > 8).sum()), peak=int(d.max()),
           bbox=[int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
           grad_changed_q=q(g[ch]), grad_band_q=q(g[band]),
           frac_changed_on_edges_gt16=float((g[ch] > 16).mean()), frac_band_on_edges_gt16=float((g[band] > 16).mean()),
           frac_isolated_le2=float((n[ch] <= 2).mean()),
           mean_signed_VS_minus_A=(c[ch] - a[ch]).mean(0).round(2).tolist())
print(json.dumps(out))
