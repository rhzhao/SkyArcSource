"""Same defect in E2/noise.py (first E2 job): recompute its town busy differences with the r3 net() rule. Archives read-only."""
import csv, json
from itertools import combinations
from pathlib import Path
P = Path(__file__).resolve().parent; O = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/runs'); s = (P/'phone.py').read_text()
g = {'sel': lambda r, w: [x for x in r if w[0] <= x['t'] < w[1]]}; exec(s[s.index('def ns('):s.index('T = lambda')]+s[s.index('def net('):s.index('def bins(')], g)
J = json.loads((P.parent/'noise.json').read_text()); R = {}
for t in J['takes']: R[t['run']] = [dict(t=g['ns'](r['t'], 5), a=g['ns'](r['gpu_start_s']), b=g['ns'](r['gpu_end_s'])) for r in csv.DictReader(open(O/t['run']/'data/flight.csv'))]
b = {k: g['busy'](v, (737000, 960000)) for k, v in R.items()}; out = []
for kind in ('null', 'real'):
    for x in J[kind]: out.append(dict(kind=kind, a=x['a'], b=x['b'], heat=str(x['heat']), old=x['win']['town']['busy'], new=round(b[x['a']]-b[x['b']], 3)))
with open(P/'noise_busy.csv', 'w', newline='') as f: w = csv.DictWriter(f, out[0], lineterminator='\n'); w.writeheader(); w.writerows(out)
q = [x for x in out if x['kind'] == 'real' and x['a'].startswith('five4')]; print('A vs F, heat 1:', [(x['a'], x['b'], x['old'], x['new']) for x in q])
print('largest change', max(abs(x['old']-x['new']) for x in out), 'null warm max old/new', *(max(abs(x[k]) for x in out if x['kind'] == 'null' and x['heat'] == '[[1], [1]]') for k in ('old', 'new')))
