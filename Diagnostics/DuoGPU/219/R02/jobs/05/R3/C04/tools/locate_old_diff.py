"""Re-locate the old RC1 C-arm (frustum tile cull) pixel diffs vs A, Mac q1 dusk nora-photos.
Usage: python3 -I locate_old_diff.py A.bmp C.bmp  -> prints clusters of >8-level pixels."""
import sys, json, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import numpy as np
import bmp

a, c = bmp.read(sys.argv[1]), bmp.read(sys.argv[2])
d = np.abs(a - c).max(2)
out = {'size': list(a.shape[:2]), 'pixels': int((d > 0).sum()), 'over2': int((d > 2).sum()),
       'over8': int((d > 8).sum()), 'max': int(d.max())}
ys, xs = np.nonzero(d > 8)
# Simple 24px clustering.
cl = []
for y, x in zip(ys, xs):
    for k in cl:
        if abs(k['cx'] - x) < 24 and abs(k['cy'] - y) < 24:
            k['n'] += 1; k['x0'] = min(k['x0'], x); k['x1'] = max(k['x1'], x)
            k['y0'] = min(k['y0'], y); k['y1'] = max(k['y1'], y); break
    else:
        cl.append(dict(cx=int(x), cy=int(y), n=1, x0=int(x), x1=int(x), y0=int(y), y1=int(y)))
for k in cl:
    for key in list(k):
        k[key] = int(k[key])
    y, x = k['cy'], k['cx']
    k['A_rgb'] = a[y, x].tolist(); k['C_rgb'] = c[y, x].tolist()
    k['frac_xy'] = [round(x / a.shape[1], 4), round(y / a.shape[0], 4)]
out['clusters'] = cl
y, x = np.unravel_index(int(d.argmax()), d.shape)
out['peak'] = dict(x=int(x), y=int(y), A=a[y, x].tolist(), C=c[y, x].tolist())
# Dominant sign: C darker/brighter, and whether C pixel looks like sky/sea (blue-dominant).
sel = d > 8
out['C_minus_A_mean'] = (c[sel] - a[sel]).mean(0).round(1).tolist() if sel.any() else None
print(json.dumps(out, indent=1))
