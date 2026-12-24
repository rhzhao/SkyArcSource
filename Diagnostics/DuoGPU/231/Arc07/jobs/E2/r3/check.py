"""r3 self-check: old vs new, additivity, a brute-force union, and synthetic folders/spans."""
import csv, json, re
from pathlib import Path
P = Path(__file__).resolve().parent; O = P.parent/'phone'; D = P.parents[2]
rd = lambda p: list(csv.DictReader(open(p)))
# 1 files whose numbers must not move
same = {f: (O/f).read_bytes() == (P/f).read_bytes() for f in ('runs.csv', 'display.csv', 'bins.csv')}
a, b = rd(O/'pairs.csv'), rd(P/'pairs.csv'); moved = {k for x, y in zip(a, b) for k in x if x[k] != y[k]}; assert len(a) == len(b)
print('unchanged files', same, '| pairs.csv columns that moved', moved)
# 2 brute force from raw text: merged length of all spans up to the window end, minus the same up to its start
ns = lambda s: int(s.replace('.', '')+'0'*(9-len(s.split('.')[1]))); W = dict(town=(7.37, 9.6), sub0=(7.37, 8.6), dome=(8.6, 9.6), east=(16.3, 17.3), low=(18.5, 19.5), away=(19.6, 20.6))
def union(v):
    t = 0; hi = None; lo = None
    for x, y in sorted(v):
        if hi is None or x > hi: t += 0 if hi is None else hi-lo; lo, hi = x, y
        else: hi = max(hi, y)
    return t+(hi-lo if hi is not None else 0)
new = {(r['run'], r['window']): r for r in rd(P/'gpu.csv')}; old = {(r['run'], r['window']): r for r in rd(O/'gpu.csv')}; out = []; bad = 0
for d in dict.fromkeys(k[0] for k in new):
    f = [(round(float(r['t'])*100000), ns(r['gpu_start_s']), ns(r['gpu_end_s'])) for r in rd(D/'runs'/d/'data/flight.csv')]
    for w, (lo, hi) in W.items():
        lo, hi = round(lo*100000), round(hi*100000); n = sum(lo <= x[0] < hi for x in f); t = union([x[1:] for x in f if x[0] < hi])-union([x[1:] for x in f if x[0] < lo]); r = new[d, w]
        bad += abs(t/1e6-float(r['busy_total_ms'])) > 1e-9; out.append(dict(run=d, window=w, frames=n, old_ms=float(old[d, w]['busy']), new_ms=float(r['busy']), change_ms=float(r['busy'])-float(old[d, w]['busy']), entry_overlap_ms=float(r['entry_overlap_ms'])))
    s, m, t = (float(new[d, k]['busy_total_ms']) for k in ('sub0', 'dome', 'town')); bad += abs(s+m-t) > 1e-9
    q = {k: old[d, k] for k in ('sub0', 'dome', 'town')}; e = sum(float(q[k]['busy'])*int(q[k]['n']) for k in ('sub0', 'dome'))/int(q['town']['n'])-float(q['town']['busy']); print(d, 'old split excess', round(e, 3), 'new', round((s+m-t)/int(q['town']['n']), 9))
print('brute-force or additivity failures', bad)
with open(P/'busy_change.csv', 'w', newline='') as f: w = csv.DictWriter(f, out[0], lineterminator='\n'); w.writeheader(); w.writerows(out)
for r in out: print(r['run'], r['window'], *(round(r[k], 3) for k in ('old_ms', 'new_ms', 'change_ms', 'entry_overlap_ms')))
# 3 synthetic: two windows sharing an overlap, a frame swallowed by an earlier one, a gap
src = (P/'phone.py').read_text(); ns_ = {'sel': lambda rows, w: [x for x in rows if w[0] <= x['t'] < w[1]]}; exec(src[src.index('def net('):src.index('def bins(')], ns_)
R = [dict(t=0, a=0, b=100), dict(t=1, a=50, b=150), dict(t=2, a=60, b=140), dict(t=3, a=200, b=260)]
got = [ns_['net'](R, w) for w in ((0, 1), (1, 3), (3, 4), (0, 4))]; print('synthetic', got); assert got == [(100, 0), (50, 50), (60, 0), (210, 0)]
print('busy pairs'); 
for x, y in zip(a, b):
    if x['window'] == 'town' and x['reference'] in ('02-f', '09-f', '01-f'): print(x['reference'], x['item'], round(float(x['busy']), 3), '->', round(float(y['busy']), 3))
