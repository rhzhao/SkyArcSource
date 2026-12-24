"""E2 checks of v7 against real archives: chronology on the nine 231 flights, base-page counts, mirror facade ranges, 221 device uniforms, unconstrained slots, display rule on 21 photo flights."""
import csv, hashlib, json, math, runpy, struct, sys
from pathlib import Path
import numpy as np
np.seterr(all='ignore'); sys.dont_write_bytecode = True
V = Path(__file__).resolve().parent; D = V.parents[2]; E = D/'jobs/E1/v7'; S = E/'samples/v7'; O = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406'); G = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/frames/b221/images')
rd = lambda p: list(csv.DictReader(open(p))); js = lambda p: json.loads(Path(p).read_text()); N = runpy.run_path(str(S/'duo-nora.py')); H = runpy.run_path(str(E/'chronology232.py')); out = {}
# 1 chronology with genuine controller stamps and the genuine launch ledger
runs = sorted(d for d in (D/'runs').iterdir() if d.name[:2] in {f'{i:02}' for i in range(1, 10)}); led = [js(p) for p in sorted((D/'device').glob('start-*.json'))]; ok = []; res = {}
for d in runs:
    w = H['bounds'](*(js(d/f'{k}.json') for k in ('before', 'spec', 'ended', 'after')))
    try: w['debit'] = H['debit'](d, w, led)
    except ValueError as e: res[d.name] = str(e); continue
    r = [dict(a, **b) for a, b in zip(rd(d/'data/flight.csv'), rd(d/'data/nora.csv'))]; t = H['telemetry'](r, set(), w); ok.append(dict(chronology=t)); res[d.name] = dict(lead=t['drawables']['lead']['skips'], formal=t['drawables']['formal']['skips'], undisplayed_formal=t['drawables']['formal']['undisplayed'])
try: g = H['ordered'](ok); out['ordered_231'] = dict(accepted=True, runs=len(ok), slack_s=(g['common_offset_ticks'][1]-g['common_offset_ticks'][0])/1e8, min_cooldown_s=min(x['cooldown_us'] for x in g['gaps'])/1e6)
except ValueError as e: out['ordered_231'] = dict(accepted=False, reason=str(e), runs=len(ok))
out['runs_231'] = res
# 2 would the strict display rule reject real photo flights?
ph = {}
for d in sorted((O/'runs').iterdir()):
    if (d/'record.json').exists() and js(d/'record.json')['mode'] == 'nora-photos':
        f, n = rd(d/'data/flight.csv'), rd(d/'data/nora.csv'); ph[d.name] = [sum(int(a['skips']) for a in f if float(a['t']) >= 0), sum(float(a['present_s']) <= 0 or b['displayed'] != '1' for a, b in zip(f, n) if float(a['t']) >= 0)]
out['photo_formal_skips_or_undisplayed'] = {k: v for k, v in ph.items() if any(v)}; out['photo_flights'] = len(ph)
# 3 own route and cull
P = runpy.run_path(str(D/'jobs/E2/r3/phone.py'), run_name='x') if False else None
src = (D/'jobs/E2/r3/phone.py').read_text(); ns = dict(np=np, math=math, csv=csv, D1=O/'jobs/D1', rd=rd); exec(src[src.index('K = np.array('):src.index('def counts(')], ns)
C, rad, reach, rng, fx, fy = (ns[k] for k in ('C', 'rad', 'reach', 'rng', 'fx', 'fy')); expected = [x[0] for x in N['expected232'](0)]; rec = {x['index']: x for x in map(json.loads, (S/'TEST-DAY/data/capture232.jsonl').read_text().splitlines())}
bad = []; margins = []
def merge(v):
    o = []
    for p, a, b in v:
        if o and o[-1][0] == p and o[-1][2] == a: o[-1][2] = b
        else: o.append([p, a, b])
    return o
for i in expected:
    p, eye = ns['pose'](round(i/30*100000)); f = (p-eye)/30.5; r = np.cross(f, [0, 1, 0]); r /= np.linalg.norm(r); up = np.cross(r, f)
    v = C.copy(); v[:, 1] *= -1; v = v-eye; z = v@f; x = v@r*fx; y = v@up*fy         # mirrored world seen by the main camera
    side = np.stack([(z+x)/math.hypot(1, fx), (z-x)/math.hypot(1, fx), (z+y)/math.hypot(1, fy), (z-y)/math.hypot(1, fy)]).min(0)+rad; m = np.minimum(side, .18*reach+rad-np.linalg.norm(C-eye, axis=1))
    mine = merge([(int(rng[k][0]), rng[k][1], rng[k][2]) for k in np.flatnonzero(m >= 0)]); theirs = merge([(q[0], q[3], q[4]) for q in rec[i]['binding']['draws_mirror'] if q[0]])
    margins.append(float(np.abs(m).min()))
    if [list(q) for q in mine] != theirs: bad.append(i)
out['mirror_facade'] = dict(frames=len(expected), mismatch=bad, min_margin_m=min(margins))
# 4 base page against genuine 231 device rows of the unablated F at the same simulation tick
ref = {}; hit = set(); wrong = 0; n = 0
for i in expected: b = [q for q in rec[i]['binding']['draws_main'] if not q[0]]; ref[(i+60)*4] = (i, sum(q[4]-q[3] for q in b)//3, len(b))
for d in ('01-f', '02-f', '09-f'):
    for a, c in zip(rd(D/'runs'/d/'data/flight.csv'), rd(D/'runs'/d/'data/route218.csv')):
        k = round((float(a['t'])+2)*120)
        if k in ref: n += 1; hit.add(ref[k][0]); wrong += (int(c['base_tris']), int(c['base_draws'])) != ref[k][1:]
out['base_page_vs_231_F'] = dict(rows=n, positions=len(hit), wrong=wrong)
# 5 genuine 221 device uniforms: do the frozen references agree, and which slots does v7 leave open?
real = {}; miss = []
for run, per in (('02-GP-d0q1', 0), ('01-GP-d1q1', 1)):
    for k, i in enumerate((150, 264, 429, 504, 549), 1):
        g = js(G/f'epAE/{run}/data/Nora-{k:02}.gp219.json')['inputs']; u = g['globals']; real[i, per] = g
        if N['digest232'](u[48:80]+u[88:92]+u[188:192]) != N['LIGHT232'][i, per]: miss.append((i, per))
        try: N['lighting232'](N['floats232'](u, 192), per, i)
        except ValueError as e: miss.append((i, per, str(e)))
out['light_vs_221_device'] = dict(points=len(real), mismatch=miss)
app = js(S/'TEST-DAY/data/nora219.json'); meta = dict(arm='F', period=0); f0 = rd(S/'TEST-DAY/data/flight.csv')[210]; n0 = rd(S/'TEST-DAY/data/nora.csv')[210]; tile = next(x for x in (S/'TEST-DAY/launch.log').read_text().splitlines() if x.startswith('S07Tiles')); r0 = rec[150]['binding']
call = lambda b: N['binding232'](b, meta, app, 150, 211, dict(f0, **n0), tile, {}); call(json.loads(json.dumps(r0))); free = []
for k in range(192):
    b = json.loads(json.dumps(r0)); w = struct.unpack('<f', struct.pack('<I', b['main']['globals'][k]))[0]
    for v in ('main', 'mirror'): b[v]['globals'][k] = struct.unpack('<I', struct.pack('<f', struct.unpack('<f', struct.pack('<I', b[v]['globals'][k]))[0]+.5))[0]
    try: call(b); free.append(k)
    except ValueError: pass
names = 'vp inv body light district eye origin sun controls tail flap power gear size direction pavement flight panel engine seat page system tanks pulse aero climate optics atmosphere canopy_origin parallel_field leaf_center'.split(); off = [0, 16, 32, 48, 64, *range(80, 120, 4), 120, *range(132, 192, 4)]
name = lambda k: names[max(j for j, o in enumerate(off) if o <= k)]
nz = sorted({k for g in real.values() for k in free if g['globals'][k]}); out['open_uniform_slots'] = dict(count=len(free), fields=sorted({name(k) for k in free}, key=names.index), nonzero_on_device=len(nz), device_fields=sorted({name(k) for k in nz}, key=names.index), fixture_zero_but_device_nonzero=sorted({name(k) for k in nz if not r0['main']['globals'][k]}, key=names.index))
# 6 what the old GP receipt binds that 232 never records
g = real[264, 0]; out['gp_inputs_only'] = [k for k in g if k not in ('active', 'camera', 'globals', 'library', 'period', 'planar', 'quality', 'uploads', 'mirror', 'traffic')]; out['trace_keys'] = list(g['trace'])
(V/'archive.json').write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))
