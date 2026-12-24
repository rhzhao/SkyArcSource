"""Independent numpy reference for route.rs on the 22 real pages. Reads B/r1/tmp/pages only.
python3 -B route_ref.py            write route_ref.csv (page, day, dusk back-lit glass area share)
python3 -B route_ref.py FILE.csv   compare the Rust output with it and refuse an all-zero table"""
import csv, sys
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent; P = H.parents[1] / 'B/r1/tmp/pages'
SUN = {'day': (.63, .92, .42), 'dusk': (-.46, .162, -1.)}
def table():
    out = []
    for k in range(1, 23):
        v = np.fromfile(P / f'{k:02}.v', np.uint8).reshape(-1, 24); i = np.fromfile(P / f'{k:02}.i', '<u4').reshape(-1, 3)
        p = v[:, :12].copy().view('<f4').astype(float); a, b, c = (p[i[:, j]] for j in range(3)); x = np.cross(b - a, c - a)
        area = np.sqrt((x * x).sum(1)) / 2; glass = np.isin(v[i[:, 0], 15], (32, 37, 63))
        out.append([k] + [area[glass & (x[:, 0] * s[0] + x[:, 1] * s[1] + x[:, 2] * s[2] < 0)].sum() / area.sum() for s in SUN.values()])
    return out
if len(sys.argv) == 1:
    with open(H / 'route_ref.csv', 'w', newline='') as f: w = csv.writer(f); w.writerow(['page', *SUN]); w.writerows([k, f'{a:.6f}', f'{b:.6f}'] for k, a, b in table())
else:
    r, q = (list(csv.DictReader(open(p))) for p in (H / 'route_ref.csv', sys.argv[1])); assert [x['page'] for x in r] == [x['page'] for x in q] and len(r) == 22
    gap = max(abs(float(x[s]) - float(y[s])) for x, y in zip(r, q) for s in SUN); some = sum(float(y['day']) > 0 for y in q)
    print('largest gap', gap, 'pages with back-lit glass', some); assert gap < 1e-3 and some == 21; print('PASS')
