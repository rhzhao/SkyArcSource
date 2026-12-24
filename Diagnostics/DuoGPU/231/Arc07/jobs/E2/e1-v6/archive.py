"""E2 recheck from original archives: clock, frame table, constants, 2,067 control and near-miss historical patterns."""
import csv, json, runpy, sys, hashlib
from pathlib import Path
import numpy as np
sys.dont_write_bytecode = True
V = Path(__file__).resolve().parent; J = V.parent.parent; E = J/'E1'; S = E/'samples/v6'; O = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406'); D1 = O/'jobs/D1'
out = {}; f32 = np.float32; bits = lambda x: int(np.asarray(x, f32).view('u4'))
N = runpy.run_path(str(S/'duo-nora.py'))
# frame table against the planning CSV, and against the route rule in FP32
spec = list(csv.DictReader(open('/Volumes/SkyArcStorage/SideChat/2026-12-21-GPU230/capture-manifest-spec.csv')))
day = list(N['expected232'](0))
want = [(int(r['formal_index']), int(r['serial']), int(r['expected_marker']), [x for x in (r['fixed_image'], r['motion_image']) if x]) for r in spec]
out['frame_table'] = dict(equal=day == want, readbacks=len(day), files=sum(len(x[3]) for x in day), segments=[sum(228 <= x[0] <= 287 for x in day), sum(459 <= x[0] <= 518 for x in day)], dusk=[x[:3] for x in N['expected232'](1)])
clk = lambda k: (f32(k)-f32(2)*f32(30))/f32(30)
cam = [json.loads(x) for x in (S/'camera_cpu.jsonl').read_text().splitlines()]
tick = [bits(f32((k-60)*4+240+2)/f32(120)) for k in range(690)]
out['clock'] = dict(rows=690, host_vs_validator=sum(bits(clk(k)) != N['f32bits232'](N['f32232']((k-60)/30)) for k in range(690)), host_vs_e1_cpu=sum(bits(clk(k)) != cam[k][0] for k in range(690)), sim_tick=sum(tick[k] != N['f32bits232'](N['f32232'](((k-60+60)*4+2)/120)) for k in range(690)))
# constants rebuilt from the D1 tables
par = {}
for r in csv.DictReader(open(D1/'parent.csv')): par.setdefault(int(r['serial']), []).append([int(r['page']), int(r['first_index']), int(r['end_index'])])
h = lambda v: hashlib.sha256(json.dumps(v, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
pg = {int(r['page']): r for r in csv.DictReader(open(D1/'pages.csv'))}; P = N['PARENTS232']; get = P.get if isinstance(P, dict) else P.__getitem__
idx = [x[0] for x in day]
out['constants'] = dict(parents_bad=[i for i in idx if get(i) != h(par.get(i+61, []))], width_bad=[p for p in pg if N['WIDTHS232'][p] != int(pg[p]['width'])], length_bad=[p for p in pg if N['LENGTHS232'][p] != 3*int(pg[p]['triangles'])],
    vertex_bad=[p for p in pg if N['CITY_V_BYTES232'][p]/24 != int(pg[p]['vertices'])], total_index=sum(N['LENGTHS232'])//3)
# archived images through E1's comparator, then patterns that nearly repeat the old one
K = runpy.run_path(str(E/'compare232.py')); rec = {a: json.loads((O/f'runs/r5-day-{a}/record.json').read_text())['hashes'] for a in ('F', 'FT')}
mine = {s['shot']: s for s in json.loads((J/'E2/replay.json').read_text())['shots']}; near = {}
out['negative_2067'] = {}
for k in range(1, 6):
    n = f'Nora-{k:02}.png'; a, b = (K['decode'](O/f'runs/r5-day-{x}/data'/n, rec[x]['data/'+n]) for x in ('F', 'FT')); d = K['delta'](a, b)
    out['negative_2067'][n] = dict(points=d['nonzero_pixels'], peak=d['maximum'], same_as_E2=d['signed_sha256'] == mine[n]['map_sha'] and d['nonzero_pixels'] == mine[n]['ft_minus_f'], flagged=d['signed_sha256'] == K['HISTORICAL'][n] and d['nonzero_pixels'] > 0)
    if k == 4:
        A = np.frombuffer(a, 'u1').reshape(2007, 2853, 4); X = np.frombuffer(b, 'u1').reshape(2007, 2853, 4); ch = np.argwhere((A != X).any(2))
        def flag(img, base=a): q = K['delta'](base, img.tobytes()); return dict(points=q['nonzero_pixels'], flagged=q['signed_sha256'] == K['HISTORICAL'][n])
        y = X.copy(); y[0, 0, 0] ^= 1; near['old pattern plus 1 pixel'] = flag(y)
        y = X.copy(); y[tuple(ch[0])] = A[tuple(ch[0])]; near['old pattern minus 1 pixel'] = flag(y)
        y = A.copy(); half = ch[:len(ch)//2]; y[half[:, 0], half[:, 1]] = X[half[:, 0], half[:, 1]]; near['half of old pattern'] = flag(y)
        near['reversed direction'] = flag(A, b)
out['near_history'] = near
# do real 228-230 photo flights share timestamps? and does the archived track stay equal between runs?
runs = [d for d in sorted((O/'runs').glob('r?-day-F'))]; col = [[(q['submit_s']) for q in csv.DictReader(open(d/'data/nora.csv'))] for d in (*runs, S/'TEST-DAY', S/'TEST-DAY-F2')]
out['submit_times'] = dict(real_day_F_runs=[d.name for d in runs], real_pairs_equal=[col[i] == col[j] for i in range(len(runs)) for j in range(i)], e1_fixture_F_and_F2_equal=col[-1] == col[-2])
(V/'archive.json').write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))
