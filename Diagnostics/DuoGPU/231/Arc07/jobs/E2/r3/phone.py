"""E2 independent recount of the nine Build 231 flights. Raw logs only, integer ns clocks, own parser, own route and cull.
Sign: reference F minus item, positive = item shorter. Nothing under D/analysis* or D/adjudicate.py is read."""
import csv, hashlib, json, math, zlib
from bisect import bisect_right
from datetime import datetime
from fractions import Fraction as Q
from pathlib import Path
from statistics import median
import numpy as np
np.seterr(all='ignore')
P = Path(__file__).resolve().parent; D = P.parents[2]
# r3: exact timing set. Traces, ordinary launches and later folders never enter; a missing or linked flight stops the run.
NAMES = '01-f 02-f 03-facade-color 04-half-blocks 05-wall-constant 06-facade-no-rt 07-no-planar 08-color-half 09-f'.split()
RUN = [D/'runs'/k for k in NAMES]; assert all(d.is_dir() and not d.is_symlink() for d in RUN), 'missing flight'
IGNORED = sorted(d.name for d in (D/'runs').iterdir() if d.name not in NAMES)
D1 = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/jobs/D1')
rd = lambda p: list(csv.DictReader(open(p, newline=''), strict=True)); js = lambda p: json.loads(p.read_text())
ACT = dict(zip('f facade-color half-blocks wall-constant facade-no-rt no-planar color-half'.split(), range(1, 8)))
LIB = {2: 'fbd6d5637eac7ef3926cfee0a43b3c059571f99c6e9f51942470670de604098e', 4: 'd1cdc45df9dd288d56e84d69b7d328ba38e5ecce32d61c8561ed717e3027dbf5', 5: 'dc6a64068c342d438bc3233ab410f6bc44341371f73172645bfac9f8558f2f02'}; LIB[7] = LIB[2]
F_SHA = 'd9148967f64ce605b3cbac2dcfeda91934b2ad2a6ac4b8209141c321d0a47378'
def ns(s, scale=9):                      # exact decimal text -> integer, never through float
    neg = s.startswith('-'); a, _, b = s.lstrip('-').partition('.'); assert len(b) <= scale and (a+b).isdigit()
    v = int(a)*10**scale+int(b.ljust(scale, '0')); return -v if neg else v
T = lambda s: ns(s, 5)                    # route clock in 10 us units
WIN = dict(town=(737000, 960000), sub0=(737000, 860000), dome=(860000, 960000), east=(1630000, 1730000), low=(1850000, 1950000), away=(1960000, 2060000))
CUT = dict(lead=(-200000, 0), first02=(0, 20000), to05=(20000, 50000), full=(0, 2100000), from05=(50000, 2100000), from1=(100000, 2100000), from2=(200000, 2100000))
# --- route and cull
K = np.array([[-2, -825, 534, -2490, 149, -18, -23, 3, -1, 0, 0, 14], [5, 304, 371, -2703, 175, -27, -38, 6, -2, -4.3, -24, 15.8], [8.8, 1015, 263, -2867, 199, -29, -45, 6, 3, 4.5, 31, 13.6], [11.1, 1484, 209, -2975, 210, -17, -48, 5, 2, 0, 10, 12],
    [14.3, 2187, 167.6, -3122, 227, -10, -47, 5, 1, 0, 1, 10.65], [16.8, 2769, 152.6, -3238, 241, 15, -44, 2, 33, 1, 0, 7.8], [18.3, 3123, 207, -3300, 231, 48, -40, -3, 0, 2, 0, -1], [21, 3739, 321, -3398, 226, 34, -33, -1, -4, 2, 6, -1]])
PAN = [0, -3.2, 2.15, 1, 1.5, 2.25, 0, 0]
def pose(t5):
    t = round((t5/1e5+2)*120)/120-2; i = min(int(np.searchsorted(K[1:, 0], t, 'left')), 6); a, b = K[i], K[i+1]; h = b[0]-a[0]; u = (t-a[0])/h
    c0, c1, c2 = a[1:4], h*a[4:7], h*h*a[7:10]/2; d, e, f = b[1:4]-c0-c1-c2, h*b[4:7]-c1-2*c2, h*h*b[7:10]-2*c2
    c3, c4, c5 = 10*d-4*e+f/2, -15*d+7*e-f, 6*d-3*e+f/2
    p = c0+u*(c1+u*(c2+u*(c3+u*(c4+u*c5)))); v = (c1+u*(2*c2+u*(3*c3+u*(4*c4+u*5*c5))))/h; s = u**3*(10+u*(6*u-15))
    pit = math.radians(a[11]+s*(b[11]-a[11])); yaw = math.atan2(v[0], -v[2])+math.radians(PAN[i]+s*(PAN[i+1]-PAN[i]))
    return p, p+30.5*np.array([-math.sin(yaw)*math.cos(pit), math.sin(pit), math.cos(yaw)*math.cos(pit)])
tl = rd(D1/'tiles.csv'); first = {}
for i, r in enumerate(tl): first.setdefault(r['page'], i)
C = np.array([[float(r[k]) for k in ('cx', 'cy', 'cz')] for r in tl]); rad = np.array([float(r['radius']) for r in tl]); reach = np.array([float(r['reach']) for r in tl])
ident = np.array([i-first[r['page']] for i, r in enumerate(tl)]); keep = ((ident ^ (ident >> 3)) & 1) == 0
rng = [(r['page'], int(r['first_index']), int(r['end_index'])) for r in tl]; fy = 1/math.tan(math.radians(39)/2); fx = fy*2007/2853
def counts(p, eye):
    f = (p-eye)/30.5; r = np.cross(f, [0, 1, 0]); r /= np.linalg.norm(r); up = np.cross(r, f); v = C-eye; z = v@f; x = v@r*fx; y = v@up*fy
    side = np.stack([(z+x)/math.hypot(1, fx), (z-x)/math.hypot(1, fx), (z+y)/math.hypot(1, fy), (z-y)/math.hypot(1, fy)]).min(0)+rad
    on = np.minimum(side, reach+rad-np.linalg.norm(v, axis=1)) >= 0; o = []
    for sel in (on, on & keep):
        n = tri = dr = 0; end = None
        for k in np.flatnonzero(sel):
            pg, a, b = rng[k]; n += 1; tri += (b-a)//3; dr += end != (pg, a); end = (pg, b)
        o += [n, tri, dr]
    return o
# --- load and admit
R = {}; admit = []
for d in RUN:
    s, m = js(d/'spec.json'), js(d/'data/nora219.json'); rec = js(d/'record.json')['hashes'] if (d/'record.json').exists() else js(d/'exception.json')['files']
    bad = [k for k, h in rec.items() if k in ('spec.json', 'before.json', 'after.json', 'ended.json', 'launch.log') or k.startswith('data/') if hashlib.sha256((d/k).read_bytes()).hexdigest() != h]
    crc = [k for k, h in m['files_crc32'].items() if f'{zlib.crc32((d/"data"/k).read_bytes()):08x}' != h]
    f, n, r = (rd(d/'data'/x) for x in ('flight.csv', 'nora.csv', 'route218.csv')); assert len(f) == len(n) == len(r) == m['rows']
    act = ACT[s['ablate']]; rows = []; err = 0; miss = 0; worst = 0; near = 0
    for i, (a, b, c) in enumerate(zip(f, n, r), 1):
        ok = a['t'] == b['t'] and a['id'] == b['id'] and b['serial'] == c['serial'] == str(i) and b['uploads'] == c['uploads'] and b['charged_bytes'] == c['charged'] and a['status'] == '4' and (a['period'], a['weather'], a['quality'], a['rt'], a['fx'], a['w'], a['h'], a['out_w'], a['out_h'], a['low_power'], a['interrupted']) == ('0', '0', '1', '1', '1', '1536', '1081', '2853', '2007', '0', '0') \
            and b['aircraft'] == 'Arc07' and b['shot'] == '0' and b['present_seen'] == '1' and c['library_sha256'] == F_SHA and c['library'] == '2' and c['used231'] == str(act) and (c['skipped231'] == ('1' if act == 6 else '0')) and c['planar'] == ('0' if act == 6 else '1')
        err += not ok; t = T(a['t']); p, eye = pose(t); gap = lambda q: float(np.abs(np.r_[q[0]-[float(a[k]) for k in 'xyz'], q[1]-[float(b[k]) for k in ('cx', 'cy', 'cz')]]).max())
        if gap((p, eye)) > .01:           # the 5-decimal clock can sit on a half tick, try the neighbour tick once
            near += 1; p, eye = min((pose(t+j) for j in (-20, 20)), key=gap)
        worst = max(worst, gap((p, eye)))
        miss += counts(p, eye) != [int(c[k]) for k in ('face_tiles', 'face_tris', 'face_draws', 'half_face_tiles', 'half_face_tris', 'half_face_draws')]
        rows.append(dict(t=t, a=ns(a['gpu_start_s']), b=ns(a['gpu_end_s']), show=ns(a['present_s']), heat=int(a['thermal']), bat=int(b['battery_state']), up=int(b['uploads']), by=int(b['charged_bytes']), skip=int(a['skips']), stream=int(a['streaming']), c=c))
    assert all(y['t'] > x['t'] and y['a'] > x['a'] for x, y in zip(rows, rows[1:])) and all(0 < x['a'] < x['b'] for x in rows)
    lab = {k: v for k, v in m['lab']['libs'].items() if v['loaded']}; heat = [x['heat'] for x in rows]+[m['end_thermal']]; sw = [x['t']/1e5 for x, y in zip(rows[1:], rows) if x['heat'] != y['heat']]
    w = dict(run=d.name, ablate=s['ablate'], rows=len(rows), start=s['at'][11:19], heat=sorted(set(heat)), heat_switch_t=sw, battery=sorted({x['bat'] for x in rows}|{m['end_battery_state']}), hash_bad=bad, crc_bad=crc, row_errors=err, diag_ok=m['diag231'] == dict(error='', selected=act, sha256=LIB.get(act, '')),
        route_max_err_m=round(worst, 5), half_tick_rows=near, facade_count_mismatch_rows=miss, skips_lead=sum(x['skip'] for x in rows if x['t'] < 0), skips_formal=sum(x['skip'] for x in rows if x['t'] >= 0), no_display_lead=sum(x['show'] <= 0 for x in rows if x['t'] < 0), no_display_formal=sum(x['show'] <= 0 for x in rows if x['t'] >= 0), last_t=rows[-1]['t']/1e5,
        excluded=len(set(heat)) != 1, reason='thermal change' if len(set(heat)) != 1 else '')
    for k in ('town', 'sub0', 'dome', 'east'): q = [x for x in rows if WIN[k][0] <= x['t'] < WIN[k][1]]; w[k+'_uploads'] = [sum(x['up'] for x in q), sum(x['by'] for x in q)]
    q = [x for x in rows if x['t'] < WIN['town'][0]]; w['prior_uploads'] = [sum(x['up'] for x in q), sum(x['by'] for x in q)]
    admit.append(w); R[d.name] = rows
idle = []
for a, b in zip(RUN, RUN[1:]): idle.append(dict(after=a.name, before=b.name, idle_s=round((datetime.fromisoformat(js(b/'spec.json')['at'])-datetime.fromisoformat(js(a/'ended.json')['at'])).total_seconds(), 3)))
# --- windows
def sel(rows, w): return [x for x in rows if w[0] <= x['t'] < w[1]]
span = lambda x: x['b']-x['a']
def pct(v, q):                            # frozen project rule: linear between ranks, exact rational
    v = sorted(v); z = Q(len(v)-1)*q; j = int(z); return float((v[j]+(z-j)*(v[min(j+1, len(v)-1)]-v[j]))/1000000)
def shown(rows, w):
    q = sel(rows, w); t = [x['show'] for x in q]
    if len(t) < 3 or min(t) <= 0: return dict(frames=len(q), missing_display=sum(x <= 0 for x in t))
    assert all(b > a for a, b in zip(t, t[1:])); g = [b-a for a, b in zip(t, t[1:])]; W = 10**9
    c = [(bisect_right(t, x+W)-i-1, i) for i, x in enumerate(t) if x+W <= t[-1]]; o = dict(frames=len(q), fps=float(Q(len(g)*W, t[-1]-t[0])), p95=pct(g, Q(95, 100)), p99=pct(g, Q(99, 100)), p99_nearest=sorted(g)[math.ceil(.99*len(g))-1]/1e6, longest=max(g)/1e6)
    if c: n, i = min(c); o.update(worst_frames=n, worst_t0=q[i]['t']/1e5, worst_t1=q[i+n]['t']/1e5)
    return o
def net(rows, w):
    """GPU time this window adds, integer ns: each span minus everything earlier rows already covered. Adds up over adjacent windows."""
    tot = 0; e = 0; entry = None
    for x in rows:                        # every row, so frames before the window are deducted
        if w[0] <= x['t'] < w[1]:
            if entry is None: entry = max(0, min(e, x['b'])-x['a'])
            tot += max(0, x['b']-max(e, x['a']))
        e = max(e, x['b'])
    return tot, entry or 0
busy = lambda rows, w: net(rows, w)[0]/len(sel(rows, w))/1e6
def bins(rows, w, zero):
    o = {}
    for x in sel(rows, w): o.setdefault((x['t']-zero)//10000, []).append(span(x))
    return {k: Q(median([Q(z) for z in v])) for k, v in o.items()}
def pair(a, b, k):
    w = WIN[k]; o = {}
    for tag, z in (('paired', w[0]), ('grid', 0)):
        x, y = bins(R[a], w, z), bins(R[b], w, z); c = sorted(set(x) & set(y)); d = [x[i]-y[i] for i in c]; o[tag] = float(median(d))/1e6; o[tag+'_bins'] = len(c); o[tag+'_pos'] = sum(v > 0 for v in d); o[tag+'_unmatched'] = len(set(x) ^ set(y))
    p, q = sel(R[a], w), sel(R[b], w); o['unbinned'] = float(median(map(span, p))-median(map(span, q)))/1e6; o['busy'] = busy(R[a], w)-busy(R[b], w)
    ha, hb = ({x['heat'] for x in R[z]} for z in (a, b)); why = []
    if any(z['excluded'] for z in admit if z['run'] in (a, b)): why.append('excluded run')
    if ha != hb: why.append(f'heat {sorted(ha)} vs {sorted(hb)}')
    if (sum(x['up'] for x in p), sum(x['by'] for x in p)) != (sum(x['up'] for x in q), sum(x['by'] for x in q)): why.append('uploads')
    if any(x['skip'] for x in p+q): why.append('lost drawable')
    o['blocks'] = why; return o
res = dict(ignored_folders=IGNORED, runs=admit, idle=idle, display={d: {k: shown(r, w) for k, w in {**CUT, **WIN}.items()} for d, r in R.items()}, gpu={d: {k: dict(n=len(sel(r, w)), median=float(median(map(span, sel(r, w))))/1e6, busy=busy(r, w), busy_total_ms=net(r, w)[0]/1e6, entry_overlap_ms=net(r, w)[1]/1e6, overlap=sum(y['a'] < x['b'] for x, y in zip(sel(r, w), sel(r, w)[1:]))) for k, w in WIN.items()} for d, r in R.items()})
N = [d.name for d in RUN]; pairs = [(f, i) for f in ('02-f', '09-f') for i in N if i[3:] != 'f']+[('02-f', '09-f'), ('01-f', '02-f'), ('01-f', '09-f')]+[(a, b) for i, a in enumerate(N[2:7]) for b in N[2:7][i+1:]]+[('03-facade-color', '08-color-half')]
res['pairs'] = [dict(reference=a, item=b, **{k: pair(a, b, k) for k in WIN}) for a, b in pairs]
half = {}
for d in ('02-f', '04-half-blocks', '08-color-half'):
    q = [x['c'] for x in sel(R[d], WIN['town'])]; half[d] = {k: sum(int(c[k]) for c in q) for k in ('base_tris', 'half_base_tris', 'base_draws', 'half_base_draws', 'face_tris', 'half_face_tris', 'face_draws', 'half_face_draws')}
res['half'] = half; (P/'phone.json').write_text(json.dumps(res, indent=1))
def table(name, L):
    with open(P/name, 'w', newline='') as f: w = csv.DictWriter(f, list(dict.fromkeys(k for r in L for k in r)), lineterminator='\n'); w.writeheader(); w.writerows(L)
table('runs.csv', admit); table('display.csv', [dict(run=d, window=k, **v) for d, x in res['display'].items() for k, v in x.items()]); table('gpu.csv', [dict(run=d, window=k, **v) for d, x in res['gpu'].items() for k, v in x.items()])
table('pairs.csv', [dict(reference=x['reference'], item=x['item'], window=k, **{**x[k], 'blocks': '; '.join(x[k]['blocks'])}) for x in res['pairs'] for k in WIN])
bn = []
for a, b in pairs:
    x, y = bins(R[a], WIN['town'], 737000), bins(R[b], WIN['town'], 737000)
    bn += [dict(reference=a, item=b, bin=i, t0=round(7.37+i/10, 2), ref_ms=float(x[i])/1e6 if i in x else '', item_ms=float(y[i])/1e6 if i in y else '', diff_ms=float(x[i]-y[i])/1e6 if i in x and i in y else '') for i in range(23)]
table('bins.csv', bn)
