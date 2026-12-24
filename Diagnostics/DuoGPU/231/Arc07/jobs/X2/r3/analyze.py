"""Independent reading of the host's X2 runs. Shares no code with r2/check.py. CPU only."""
import csv, json, statistics as st
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent; D = H.parents[2]; M = D/'maclab'; X = H.parent/'r2/fixture'; out = {}
# ---- pictures and words
C = M/'x2-check-01'; A = {r['arm']: r for r in csv.DictReader(open(C/'arms.csv'))}
def img(n):
    r = A[n]; b = np.fromfile(C/r['file'], np.uint8 if r['pixel_bytes']=='4' else '<u4'); return b.reshape(96,128,4)
def d(a, b): q = np.abs(img(a).astype(int)-img(b).astype(int)).max(2); return [int((q>0).sum()), int((q>1).sum()), int(q.max())]
P = {f'{a} vs {b}': d(a,b) for a,b in [('f_again','f'),('x60','f'),('f_attached','f'),('x60_backed','f'),('later_x60','later_f'),('x24','f'),('later_x24','later_f'),('bad_stale60','later_f'),('bad_greater60','f'),('bad_rint60','f'),('empty60','f_unlit')]}
wf, wx, w2 = img('words_f'), img('words_x60'), img('words_x24'); live = wf[...,0]>0
F = np.float32; raw = wf[...,1].copy().view(F); cid = np.fromfile(X/'ref_id.bin','<u4').reshape(96,128); craw = np.fromfile(X/'ref_raw.bin','<f4').reshape(96,128)
crgba = np.fromfile(X/'ref_rgba.bin', np.uint8).reshape(96,128,4); same = live & (wf[...,0]==cid); q = np.abs(img('f').astype(int)-crgba).max(2)
out['check'] = dict(pixels_over0_over1_max=P, live=int(live.sum()), coverage_x60_mismatch=int(((wx[...,0]>0)!=live).sum()),
    word_mismatch_x60=dict(zip(('material','footprint','other'), [int((wx[...,k]!=wf[...,k])[live].sum()) for k in (1,2,3)])),
    word_mismatch_x24=dict(zip(('material','footprint','other'), [int((w2[...,k]!=wf[...,k])[live].sum()) for k in (1,2,3)])),
    noninteger_material=dict(gpu=int((raw!=np.rint(raw))[live].sum()), cpu=int((craw!=np.rint(craw)).sum()), both=int(((raw!=np.rint(raw))&(craw!=np.rint(craw))&live).sum())),
    against_cpu=dict(coverage=int((live!=(cid>0)).sum()), owner=int((wf[...,0]!=cid).sum()), colour_same_owner=int((q>0)[same].sum()), colour_same_owner_max=int(q[same].max())))
# ---- timing
def rows(n): return [dict(r, loops=int(r['loops']), round=int(r['round']), us=float(r['gpu_us'])) for r in csv.DictReader(open(M/n/'timing.csv'))]
T = {n: rows(n) for n in ('x2-exact-01','x2-exact-02')}
def val(R, a, n, how):
    v = sorted(r['us'] for r in R if r['round']>0 and r['arm']==a and r['loops']==n); return dict(min=v[0], median=st.median(v), low=st.mean(v[:4]))[how]
out['timing'] = {}
for n, R in T.items():
    o = {}
    for how in ('min','low','median'):
        g = lambda a, i, j: (val(R,a,j,how)-val(R,a,i,how))/(j-i); f = lambda k: val(R,'f',k,how); x = lambda k: val(R,'x60',k,how)
        o[how] = dict(levels={a: [round(val(R,a,k,how),1) for k in (0,16,64)] for a in ('f_unlit','f','f_attached','empty60','x60','x60_backed')},
            slope_0_64=[round(g('f',0,64),2), round(g('x60',0,64),2), round(g('f',0,64)/g('x60',0,64),3)], slope_0_16=[round(g('f',0,16),2), round(g('x60',0,16),2), round(g('f',0,16)/g('x60',0,16),3)],
            slope_16_64=[round(g('f',16,64),2), round(g('x60',16,64),2), round(g('f',16,64)/g('x60',16,64),3)],
            # straight line through 16 and 64 read back at 0: far under the measured floor means loops=0 never saw shading
            back_to_0=dict(f=round(f(16)-16*g('f',16,64),1), x60=round(x(16)-16*g('x60',16,64),1), measured=[round(f(0),1), round(x(0),1)]))
    allv = [r['us'] for r in R if r['round']>0 and r['loops']==0 and r['arm']!='x60_backed']; o['slow_mode_at_loops_0'] = dict(over_2600=sum(v>2600 for v in allv), of=len(allv))
    rng = np.random.default_rng(1); b = []
    pr = {(a,k,m): st.mean(r['us'] for r in R if r['arm']==a and r['loops']==k and r['round']==m) for a in ('f','x60') for k in (16,64) for m in range(1,7)}
    for _ in range(4000):
        i, j = rng.integers(1,7,6), rng.integers(1,7,6); s = lambda a: np.median([pr[a,64,m] for m in j])-np.median([pr[a,16,m] for m in i]); b.append(s('f')/s('x60'))
    o['bootstrap_ratio_16_64'] = [round(float(np.percentile(b,p)),3) for p in (2.5,50,97.5)]; out['timing'][n] = o
(H/'analysis.json').write_text(json.dumps(out, indent=1)+'\n'); print(json.dumps(out, indent=None)[:9000])
