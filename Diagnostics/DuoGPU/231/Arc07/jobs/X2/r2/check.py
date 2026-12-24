"""Judge an output directory of `x2 check` or `x2 time`. python3 -B check.py <out dir> [--json file]
Exit 0 = every hard rule holds. 1 = a rule failed. 2 = not comparable (incomplete, wrong inputs, F unstable)."""
import csv, json, statistics as st, sys
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent; X = H/'fixture'
def fnv(b):
    b = b+bytes(-len(b)%8); h = 0xcbf29ce484222325
    for w in np.frombuffer(b,'<u8').tolist(): h = ((h^w)*0x100000001b3)&0xffffffffffffffff
    return f'{h:016x}'
def stop(code, r, why): r['verdict'] = why; print(json.dumps(r, indent=1, ensure_ascii=False)); save(r); sys.exit(code)
def save(r):
    if '--json' in sys.argv: Path(sys.argv[sys.argv.index('--json')+1]).write_text(json.dumps(r, indent=1, ensure_ascii=False)+'\n')
O = Path(sys.argv[1]); r = {}
if not (O/'status.txt').exists(): stop(2, r, 'no status.txt: the run did not finish')
r['status'] = (O/'status.txt').read_text().strip()
P = {k: v for k, v in csv.reader((O/'platform.csv').open())}; r['platform'] = P
if r['status'] != 'complete': stop(2, r, 'run stopped early')
for k, f in (('metal_fnv',H/'x2.metal'),('vertices_fnv',X/'vertices.bin'),('params_fnv',X/'params.bin')):
    if P[k] != fnv(f.read_bytes()): stop(2, r, f'{f.name} is not the frozen input')

def timing():
    rows = [x for x in csv.DictReader((O/'timing.csv').open()) if int(x['round']) > 0]; t = {}
    for x in rows: t.setdefault(int(x['loops']), {}).setdefault(x['arm'], {}).setdefault(int(x['round']), []).append(float(x['gpu_us']))
    r['pictures'] = list(csv.DictReader((O/'pictures.csv').open())); r['timing_us'] = {}
    for n, arms in t.items():
        m = {a: {k: sum(v)/len(v) for k, v in q.items()} for a, q in arms.items()}               # one mean per mirrored round
        d = {a: [m[a][k]-m['f'][k] for k in m['f']] for a in m}
        r['timing_us'][n] = {a: dict(median=round(st.median(q.values()),2), minus_f_median=round(st.median(d[a]),2), rounds_faster_than_f=sum(x<0 for x in d[a]), rounds=len(d[a])) for a, q in m.items()}
    ls = sorted(t)
    if len(ls) > 1:                                    # lighting cost per loop: does F pay for helper lanes?
        g = lambda a: (r['timing_us'][ls[-1]][a]['median']-r['timing_us'][ls[0]][a]['median'])/(ls[-1]-ls[0])
        f, x = g('f'), g('x60'); r['us_per_loop'] = dict(f=round(f,4), x60=round(x,4), ratio=round(f/x,3) if x > 0 else None)
        r['how_to_read_ratio'] = 'About 1.98-2.05: helper lanes cost F as much as real ones. About 0.96-1.0: they are free. Between: partly, or other effects. Proxy shading on this Mac only.'
    stop(0, r, 'timing recorded, pictures matched before timing. Not an iPhone or whole-frame result')
if P['mode'] == 'time': timing()

A = {x['arm']: x for x in csv.DictReader((O/'arms.csv').open())}; I = {}
for n, x in A.items():
    w, h, b = int(x['width']), int(x['height']), int(x['pixel_bytes']); raw = (O/x['file']).read_bytes()
    if len(raw) != w*h*b: stop(2, r, f'{n}: wrong size')
    I[n] = np.frombuffer(raw, np.uint8 if b == 4 else '<u4').reshape(h,w,4)
def diff(a, b):
    d = np.abs(I[a].astype(int)-I[b].astype(int)).max(2); return dict(px=int((d>0).sum()), over_1=int((d>1).sum()), max=int(d.max()))
if diff('f','f_again')['px']: stop(2, r, 'two F runs differ: not comparable')
wf, w6, w2 = I['words_f'], I['words_x60'], I['words_x24']; live = wf[...,0] > 0; n = int(live.sum())
F = np.float32; raw = wf[...,1].copy().view(F); ref = {k: np.frombuffer((X/f'ref_{k}.bin').read_bytes(), t).reshape(96,128,-1) for k, t in (('rgba',np.uint8),('id','<u4'),('raw','<f4'),('fp','<f4'))}
r['live_px'] = n
# Hard rules: this renderer against itself
rule = dict(
    x60_equals_f=diff('x60','f')['px'] == 0, attached_equals_f=diff('f_attached','f')['px'] == 0, backed_equals_f=diff('x60_backed','f')['px'] == 0,
    later_draw_x60_equals_f=diff('later_x60','later_f')['px'] == 0,
    x60_coverage=bool(((w6[...,0]>0) == live).all()), x24_coverage=bool(((w2[...,0]>0) == live).all()),
    x60_attribute_bits=bool((w6[live][:,1:] == wf[live][:,1:]).all()),
    x24_material_bits=bool((w2[live][:,1] == wf[live][:,1]).all()))
non = int((raw[live] != np.rint(raw[live])).sum()); r['noninteger_material_px'] = non
bad = {k: diff(k, b) for k, b in (('bad_stale60','later_f'),('bad_greater60','f'),('bad_rint60','f'))}
rule['stale_owner_is_caught'] = bad['bad_stale60']['px'] > 0
rule['rint_harmless_when_all_integer'] = non > 0 or bad['bad_rint60']['px'] == 0
r['rint_mistake'] = 'seen' if bad['bad_rint60']['px'] else 'not seen here: this GPU gave '+str(non)+' non-integer material values'
r['rules'] = rule; r['planted_mistakes'] = bad
r['strict_greater'] = 'seen' if bad['bad_greater60']['px'] else 'no colour change here: equal-depth owners may share a colour, so this is not proof that the order is safe'
r['x24_vs_f'] = {**diff('x24','f'), 'share_of_live': round(diff('x24','f')['px']/n,5), 'later': diff('later_x24','later_f')}
# Information only: this renderer against X1's CPU proxy
rid = ref['id'][...,0]; I['cpu'] = ref['rgba']; same = (wf[...,0] == rid) & live
rr = ref['raw'][...,0]; r['against_x1_cpu'] = dict(colour=diff('f','cpu'), owner_changed_px=int((wf[...,0] != rid).sum()), coverage_changed_px=int((live != (rid>0)).sum()),
    colour_same_owner_px=int((np.abs(I['f'].astype(int)-ref['rgba']).max(2)[same]>0).sum()), colour_same_owner_over_1=int((np.abs(I['f'].astype(int)-ref['rgba']).max(2)[same]>1).sum()),
    material_value_changed_px=int((raw[same] != rr[same]).sum()), cpu_noninteger_px=int((rr != np.rint(rr)).sum()))
ok = all(rule.values()); stop(0 if ok else 1, r, 'pass: 60-byte path equals this proxy F' if ok else 'fail: '+', '.join(k for k, v in rule.items() if not v))
