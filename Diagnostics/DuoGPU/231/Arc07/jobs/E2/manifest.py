"""E2 check of the two-segment capture manifest. Expected rows are derived here from the
frozen route rules (FP32), then compared with the planning table and archived flights. Read-only."""
import csv, json, hashlib, statistics as st, sys
from collections import Counter
from pathlib import Path
import numpy as np
E = Path(__file__).resolve().parent
O = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')
T = Path('/Volumes/SkyArcStorage/SideChat/2026-12-21-GPU230/capture-manifest-spec.csv')
f32 = np.float32
SHOTS = [150, 264, 429, 504, 549]; LEAD = 60; SEG = [(228, 287), (459, 518)]
def clock(row): return (f32(row)-f32(2)*f32(30))/f32(30)
def marker(t): return 1+sum(bool(f32(t)*f32(60) >= f32(a+b)) for a, b in zip(SHOTS, SHOTS[1:]))
motion = [i for lo, hi in SEG for i in range(lo, hi+1)]
want = []
for i in sorted(set(motion) | set(SHOTS)):
    t = clock(i+LEAD)
    want.append(dict(formal_index=str(i), serial=str(i+LEAD+1), nominal_seconds=f'{i/30:.5f}', expected_marker=f'{marker(t):02}',
        fixed_image=f'Nora-{SHOTS.index(i)+1:02}.png' if i in SHOTS else '', motion_image=f'Motion/frame-{i:04}.png' if i in motion else ''))
def check(rows):
    err = []
    if len(rows) != len(want): err.append(f'count {len(rows)} != {len(want)}')
    idx = [r['formal_index'] for r in rows]
    err += [f'duplicate {k}' for k, n in Counter(idx).items() if n > 1]
    if idx != sorted(idx, key=int): err.append('order')
    have = {r['formal_index']: r for r in rows}
    for w in want:
        r = have.get(w['formal_index'])
        if r is None: err.append('missing '+w['formal_index']); continue
        err += [f"{w['formal_index']} {k}: {r[k]!r} != {v!r}" for k, v in w.items() if r[k] != v]
    err += ['extra '+k for k in have if k not in {w['formal_index'] for w in want}]
    return err
rows = list(csv.DictReader(T.open()))
base = check(rows)
# injected faults must all be rejected
import copy
def mut(f):
    v = copy.deepcopy(rows); return check(f(v) or v)
at = {r['formal_index']: k for k, r in enumerate(rows)}
def setk(i, k, x):
    def f(v): v[at[i]][k] = x
    return f
faults = {
 'missing 0264': mut(lambda v: v.pop(at['264']) and None), 'duplicate 0500': mut(lambda v: v.insert(at['500'], dict(v[at['500']]))),
 'swap 0270/0271': mut(lambda v: v.__setitem__(slice(at['270'], at['270']+2), v[at['270']:at['270']+2][::-1])),
 'serial off by one': mut(setk('287', 'serial', '349')), 'marker 0466 as 04': mut(setk('466', 'expected_marker', '04')),
 'segment two all 04': mut(lambda v: [r.update(expected_marker='04') for r in v if 459 <= int(r['formal_index']) <= 518] and None),
 'extra 0288': mut(lambda v: v.append(dict(v[-1], formal_index='288'))), 'lost overlap file': mut(setk('504', 'motion_image', '')),
 'truncated tail': mut(lambda v: v.__delitem__(slice(-5, None)))}
# archived fixed replays: clock, marker and pose identity
KF = 'period t x y z speed mach bank yaw pitch rt fx w h out_w out_h weather'.split(); KN = 'cx cy cz agl gear aircraft throttle planar shot'.split()
poses = []; runs = []; ref = None; ref_name = None; sizes = []
for d in sorted((O/'runs').iterdir()):
    if not (d/'record.json').is_file(): continue
    rec = json.loads((d/'record.json').read_text())
    if rec['mode'] != 'nora-photos': continue
    for k, h in rec['hashes'].items():
        if hashlib.sha256((d/k).read_bytes()).hexdigest() != h: raise SystemExit('hash '+str(d/k))
    f = list(csv.DictReader((d/'data/flight.csv').open())); n = list(csv.DictReader((d/'data/nora.csv').open()))
    sizes += [p.stat().st_size for p in (d/'data').glob('Nora-*.png')]
    bad = 0
    for k, (x, y) in enumerate(zip(f, n)):
        t = clock(k)
        if x['t'] != f'{float(t):.5f}' or int(x['id']) != marker(t) or y['serial'] != str(k+1) or (y['shot'] == '1') != (k-LEAD in SHOTS): bad += 1
    pose = [tuple(x[k] for k in KF if k != 'period')+tuple(y[k] for k in KN) for x, y in zip(f, n)]
    if ref is None: ref, ref_name = pose, d.name
    diff = sum(a != b for a, b in zip(pose, ref))
    sel = [i+LEAD for i in motion]
    runs.append(dict(run=d.name, arm=rec['arm'], build=rec['build'], period=rec['period'], rows=len(f), clock_or_marker_errors=bad, pose_rows_differing=diff,
        up_seg=[sum(int(n[i+LEAD]['uploads']) for i in range(lo, hi+1)) for lo, hi in SEG], streaming_rows_seg=[sum(f[i+LEAD]['streaming'] != '0' for i in range(lo, hi+1)) for lo, hi in SEG]))
def cover(lo, hi):
    w = [i for i in range(630) if lo <= float(f'{float(clock(i+LEAD)):.5f}') < hi]
    return dict(first=w[0], last=w[-1], frames=len(w), in_motion=sum(i in motion for i in w), missing=[i for i in w if i not in motion])
out = dict(spec_errors=base, spec_sha=hashlib.sha256(T.read_bytes()).hexdigest(), rows=len(rows), readbacks=len(want), motion_files=len(motion), files=len(motion)+5, overlap=[i for i in SHOTS if i in motion],
    segments=[dict(formal=s, serial=[s[0]+61, s[1]+61], frames=s[1]-s[0]+1, seconds=[float(clock(s[0]+60)), float(clock(s[1]+60))], markers=dict(Counter(marker(clock(i+60)) for i in range(s[0], s[1]+1)))) for s in SEG],
    marker_switch=[i for i in range(1, 630) if marker(clock(i+60)) != marker(clock(i+59))], windows={k: cover(*v) for k, v in dict(town=(7.37, 9.6), dome=(8.6, 9.6), east=(16.3, 17.3)).items()},
    faults={k: dict(rejected=bool(v), first=v[:1]) for k, v in faults.items()}, raw_bytes=2853*2007*4*120, raw_gib=2853*2007*4*120/2**30,
    png_n=len(sizes), png_median=st.median(sizes), png_est_gib=st.median(sizes)*120/2**30, reference=ref_name, runs=runs)
(E/'manifest.json').write_text(json.dumps(out, indent=1)); print(json.dumps({k: v for k, v in out.items() if k != 'runs'}, indent=1))
for r in runs: print(r)
