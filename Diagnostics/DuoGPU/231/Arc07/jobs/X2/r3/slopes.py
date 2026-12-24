"""Read a `time` run of any control. python3 -B slopes.py <run dir> <control name> | --selftest
Uses only loop counts where BOTH f and x60 stand 25% above the unlit floor, and needs two of them."""
import csv, json, statistics as st, sys
from pathlib import Path
H = Path(__file__).resolve().parent
def fit(rows):
    v = {}
    for r in rows:
        if int(r['round']) > 0: v.setdefault((r['arm'], int(r['loops'])), []).append(float(r['gpu_us']))
    ns = sorted({n for _, n in v}); m = {k: st.mean(sorted(q)[:max(1,len(q)//3)]) for k, q in v.items()}   # fastest third: drops the slow clock state
    floor = st.median(m['f_unlit',n] for n in ns); ok = [n for n in ns if min(m['f',n], m['x60',n]) > 1.25*floor]
    naive = (m['f',ns[-1]]-m['f',ns[0]])/(m['x60',ns[-1]]-m['x60',ns[0]])
    if len(ok) < 2: return dict(usable_loops=ok, floor_us=round(floor,1), ratio_end_to_end=round(naive,3), verdict='not measurable: use larger loop counts')
    def slope(a): x = st.mean(ok); y = st.mean(m[a,n] for n in ok); return sum((n-x)*(m[a,n]-y) for n in ok)/sum((n-x)**2 for n in ok)
    f, x = slope('f'), slope('x60')
    return dict(usable_loops=ok, floor_us=round(floor,1), us_per_loop=dict(f=round(f,3), x60=round(x,3)), ratio=round(f/x,3), ratio_end_to_end=round(naive,3), verdict='measured')
def fake(ratio, loops, hidden=280, b=94.7, floor=2480):
    return [dict(round=k, arm=a, loops=n, gpu_us=max(floor, floor-hidden+s*n)+(380 if k == 1 else 0)) for n in loops for k in range(4) for a, s in (('f_unlit',0),('f',b),('x60',b/ratio))]
if sys.argv[1] == '--selftest':
    for r in (1, 1.98, 2.26, 2.7):
        a, b = fit(fake(r,(0,16,64))), fit(fake(r,(64,128,256))); assert abs(b['ratio']-r) < .01 and a['ratio_end_to_end'] >= r-1e-3, (a,b); print('true', r, '| 0..64 end to end reads', a['ratio_end_to_end'], '| 0,16,64 usable', a['usable_loops'], '| 64,128,256 reads', b['ratio'])
    assert 'ratio' not in fit(fake(2.26,(0,16,64))); sys.exit()
d, n = Path(sys.argv[1]), sys.argv[2]; e = json.loads((H/'controls/expected.json').read_text())[n]; p = dict(csv.reader(open(d/'platform.csv')))
if (d/'status.txt').read_text().strip() != 'complete' or p['vertices_fnv'] != e['vertices_fnv']: sys.exit('not comparable: incomplete run or another fixture')
print(json.dumps(dict(control=n, expected_if_helpers_cost=e['ratio_if_helpers_cost'], **fit(csv.DictReader(open(d/'timing.csv')))), indent=1))
