#!/usr/bin/env python3
"""X2 against XI2 on finished pictures. Reads .bgra files, writes compare.json. No GPU.
python3 -B compare.py [period ...]   needs q2x<p> and q2xi<p>; default 0 1. About 5 s."""
import json, sys
from pathlib import Path
import numpy as np
import proof as P
H = Path(__file__).resolve().parent
POSE = [int(v) for v in P.FIXED_READ.split(',')]
def get(run, s, layer=''):
    return np.fromfile(P.M/'runs'/run/layer/f'{s}-0001.bgra', np.uint8).reshape(-1, 768 if layer == 'planar' else 1536, 4)
out = []
for p in map(int, sys.argv[1:] or (0, 1)):
    x, n = f'q2x{p}-', f'q2xi{p}-'
    for s in POSE:
        F, XF = get(n+'01-F', s), get(x+'01-XF', s); a = get(n+'04-XI2', s).astype(int)-F; b = get(x+'06-X2', s).astype(int)-XF
        mF = get(x+'01-XF', s, 'main'); m = get(x+'06-X2', s, 'main').astype(int)-mF; walls = (get(x+'07-XN', s, 'main') != mF).any(2)
        ma, mb, mm = a.any(2), b.any(2), m.any(2); gone = lambda run, base: int((get(run, s) != base).any(2).sum())
        out.append(dict(period=P.PERIOD[p], serial=s, F_vs_XF=int((F != XF).any(2).sum()), XI2=int(ma.sum()), X2=int(mb.sum()), same_place=int((ma & mb).sum()), same_vectors=bool((a == b).all()),
            peak_XI2=int(abs(a).max()), peak_X2=int(abs(b).max()), over_2=int((abs(b).max(2) > 2).sum()), main=int(mm.sum()), main_peak=int(abs(m).max()), main_on_walls=int((mm & walls).sum()),
            planar=int((get(x+'06-X2', s, 'planar') != get(x+'01-XF', s, 'planar')).any(2).sum()), XI=gone(n+'03-XI', F), XI0=gone(n+'02-XI0', F), X1=gone(x+'05-X1', XF), XD=gone(x+'04-XD', XF),
            F_again=gone(n+'05-F', F), XF_again=gone(x+'08-XF', XF),
            main_at=[[int(i), int(j), *map(int, m[j, i, :3])] for j, i in zip(*np.nonzero(mm))]))
(H/'compare.json').write_text(json.dumps(out, indent=1)+'\n')
for p in sorted({r['period'] for r in out}, reverse=True):
    r = [v for v in out if v['period'] == p]; t = lambda k: sum(v[k] for v in r)
    print(p, {k: t(k) for k in ('F_vs_XF', 'XI2', 'X2', 'same_place', 'over_2', 'main', 'main_on_walls', 'planar', 'XI', 'XI0', 'X1', 'XD', 'F_again', 'XF_again')}, 'identical vectors in', t('same_vectors'), 'of', len(r), 'peak', max(v['peak_X2'] for v in r), 'main peak', max(v['main_peak'] for v in r))
    for v in r:
        if v['X2'] or v['XI2'] or v['XF_again']: print('  ', v['serial'], 'XI2', v['XI2'], 'X2', v['X2'], 'same', v['same_vectors'], 'peak', v['peak_X2'], 'over 2', v['over_2'], 'main', v['main'], v['main_peak'], 'on walls', v['main_on_walls'], 'XF again', v['XF_again'])
