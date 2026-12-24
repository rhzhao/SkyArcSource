"""E2 on E1 v9 (the e1-v8 probe, retargeted and extended): old false accepts, inside vs outside the trust root, a full 60+60 synthetic day under v8, near-repeat screen. v8/v7 are read-only."""
import csv, hashlib, json, runpy, shutil, struct, subprocess, sys, zlib
from itertools import combinations
from multiprocessing import get_context
from pathlib import Path
import numpy as np
sys.dont_write_bytecode = True
V = Path(__file__).resolve().parent; E = V.parent.parent/'E1/v9'; S7 = E.parent/'v7/samples/v7'; S = E/'samples'; G = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/frames/b221/images')
D = runpy.run_path(str(E/'compare232.py')); C = D['COLLECT']; K = C['CLOCK']; U = C['UNIFORM']; sha = lambda b: hashlib.sha256(b).hexdigest(); N = C['pinned'](S7/'duo-nora.py', C['VALIDATOR_SHA'], 'FN'); B = json.loads((S7/'SYNTHETIC-ONLY-BUNDLE.json').read_text())
get = lambda p: json.loads(Path(p).read_text()); put = lambda p, o: Path(p).write_text(json.dumps(o, sort_keys=True, indent=2)+'\n'); rd = lambda p: list(csv.DictReader(open(p)))
def opts(led): return dict(bundle=B, approved_bundle_sha256=C['TEST_BUNDLE_SHA'], validator=S7/'duo-nora.py', validator_sha256=C['VALIDATOR_SHA'], expected_pin='0'*64, debits=led, ledger_sha256=K['seal'](led))
def clone(name, src):
    d = V/'tmp'/name; d.parent.mkdir(exist_ok=True)
    if d.exists(): shutil.rmtree(d)
    subprocess.run(['cp', '-cR', str(src), str(d)], check=True); (d/'record.json').unlink(missing_ok=True) if sys.version_info >= (3, 8) else None; return d
def rows(d, f): p = d/'data/capture232.jsonl'; r = [json.loads(x) for x in p.read_text().splitlines()]; [f(x) for x in r]; p.write_text(''.join(json.dumps(x, separators=(',', ':'))+'\n' for x in r))
def table(d, name, f):
    p = d/'data'/name; q = rd(p); [f(i, x) for i, x in enumerate(q)]
    with p.open('w', newline='') as o: w = csv.DictWriter(o, q[0], lineterminator='\n'); w.writeheader(); w.writerows(q)
def seal(d):
    m = d/'data/nora219.json'; a = get(m); old = sha(m.read_bytes())
    for k in a['files_crc32']:
        b = (d/'data'/k).read_bytes(); a['files_crc32'][k] = f'{zlib.crc32(b):08x}'
        if 'files_sha256' in a: a['files_sha256'][k] = sha(b)
    put(m, a); L = d/'launch.log'; L.write_text(L.read_text().replace(old, sha(m.read_bytes())))
def ledger(ds, extra=()):                 # what a controller WOULD have to supply; built here from the folder only to separate inner from outer checks
    e = [dict(name=d.name, spec=sha((d/'spec.json').read_bytes()), at=get(d/'spec.json')['at'], ended={k: get(d/'ended.json')[k] for k in ('at', 'epoch')}, outcome='exported', snapshot_sha256=K['seal'](C['hashes'](d))) for d in ds]+list(extra)
    e.sort(key=lambda x: K['stamp'](x)); return [dict(x, ordinal=i) for i, x in enumerate(e, 1)]
def attempt(f):
    try: return dict(accepted=True, **(f() or {}))
    except Exception as x: return dict(accepted=False, reason=(type(x).__name__+': '+str(x))[:170])
F, FN = S/'TEST-DUSK-F', S/'TEST-DUSK-FN'
def two(name, change, relock=True):
    a, b = clone(name+'/TEST-DUSK-F', F), clone(name+'/TEST-DUSK-FN', FN); led0 = ledger([a, b])
    for d in (a, b): change(d); seal(d)
    led = ledger([a, b]) if relock else led0; o = opts(led)
    def go():
        for d in (a, b): put(d/'record.json', dict(C['check'](d, **o), hashes=C['hashes'](d)))
        r = D['compare']([a, b], **o); return dict(comparison=r['comparison'], source=r['source_authenticated'], timing=r['grant_timing'])
    return attempt(go)
both = lambda x, f: [f(x['binding'][k]['globals']) for k in ('main', 'mirror')]; fb = lambda v: struct.unpack('<I', struct.pack('<f', v))[0]; bf = lambda v: struct.unpack('<f', struct.pack('<I', v))[0]
def setw(ks, v): return lambda d: rows(d, lambda x: both(x, lambda g: [g.__setitem__(k, v) for k in ks]))
def swap(d):
    p = d/'data'; a, b = p/'Nora-01.png', p/'Nora-02.png'; x, y = a.read_bytes(), b.read_bytes(); a.write_bytes(y); b.write_bytes(x); r = [q['rgba_crc32'] for q in map(json.loads, (p/'capture232.jsonl').read_text().splitlines())]; rows(d, lambda q: q.update(rgba_crc32={150: r[1], 264: r[0]}.get(q['index'], q['rgba_crc32'])))
def fuel(d):                                # keep every relation v8 checks, move the weight by 60 kg
    def f(g):
        g[156] = fb(bf(g[156])-60) if bf(g[156]) > 100 else g[156]; g[157] = g[157]
        k = max((156, 158, 159), key=lambda j: bf(g[j])) if bf(g[156]) <= 100 else None
        if k: g[k] = fb(bf(g[k])-60)
        t = sum(np.float32(bf(g[j])) for j in range(156, 160)); g[155] = fb(float(t)); g[142] = fb(bf(g[155])/8200.)
    rows(d, lambda x: both(x, f))
INNER = dict(old_no_mirror=lambda d: rows(d, lambda x: x['binding'].update(draws_mirror=[])), old_no_base=lambda d: rows(d, lambda x: x['binding'].update(draws_main=[q for q in x['binding']['draws_main'] if q[0]])), old_no_traffic=lambda d: rows(d, lambda x: x['binding'].update(vehicles=[])), old_no_fine=lambda d: rows(d, lambda x: x['binding'].update(fine=[])),
    old_zero_sun=setw([88, 89, 90], 0), old_pulse=setw(range(160, 164), fb(1.)), old_power_gear=setw([92, 93, 94, *range(104, 112)], fb(1.)), old_pavement=setw(range(120, 132), fb(777.)), old_parallel=setw(range(184, 188), fb(5.)), old_formal_skip=lambda d: table(d, 'flight.csv', lambda i, x: x.update(skips='1') if i == 300 else None), old_lead_skips=lambda d: table(d, 'flight.csv', lambda i, x: x.update(skips='50') if i == 29 else None), new_fuel_minus_60kg=fuel, swap_all_resealed=swap)
def day():
    gp = {}
    for p in sorted((G/'epAE/02-GP-d0q1/data').rglob('*.gp219.json')): a = json.loads(p.read_text()); gp[a['serial']-61] = a['inputs']['globals']
    xs = sorted(gp); lin = lambda k, i: float(np.interp(i, xs, [bf(gp[x][k]) for x in xs])); src = [('TEST-DAY', 'TEST-DAY'), ('TEST-DAY-FN', 'TEST-DAY-FN'), ('TEST-DAY-F2', 'TEST-DAY-F2')]; ds = []; ratio = {x: bf(gp[x][140])/(27+73*bf(gp[x][105])**.78) for x in xs}
    fan = [bf(gp[x][140]) for x in xs]; rate = [(a-b)*30/(y-x) for x, y, a, b in zip(xs, xs[1:], fan, fan[1:])]
    for n, s in src:
        d = clone('day/'+n, S7/s); fl = rd(d/'data/flight.csv'); no = rd(d/'data/nora.csv')
        def f(q):
            i = q['index']; y, vy, sp = U['vertical_and_speed'](N['KNOTS'], i); agl = float(no[i+60]['agl'])
            def g(u):
                for k, v in U['STATIC'].items(): u[k] = fb(v)
                for k, v in ((104, sp), (136, sp), (107, agl), (133, agl), (132, y), (167, vy)): u[k] = fb(v)
                for k in U['DYNAMIC']: u[k] = fb(lin(k, i))
                s_ = bf(u[105]); u[141] = fb(62+38*s_**.58); u[153] = fb(415+475*s_**.85); u[96] = u[97] = fb(-.42*bf(u[92])); t = sum(np.float32(bf(u[j])) for j in range(156, 160)); u[155] = fb(float(t)); u[142] = fb(bf(u[155])/8200.)
            both(q, g)
        rows(d, f); seal(d); ds.append(d)
    o = opts(ledger(ds)); done = []
    def go():
        for d in ds: put(d/'record.json', dict(C['check'](d, **o), hashes=C['hashes'](d))); done.append(d.name)
        r = D['compare'](ds, **o); return dict(comparison=r['comparison'], F_pair_compared=r['F_pair_compared'], repeat_F_checked=r['repeat_F_checked'], authenticated=r['device_repeat_authenticated'], within_100us=[p['within_100us'] for p in r['separation']['pairwise']])
    r = attempt(go); r.update(checked=done, gp_positions=len(xs), gp_consecutive=sum(b-a == 1 for a, b in zip(xs, xs[1:])), gp_in_first_segment=sum(228 <= x <= 287 for x in xs), fan_rate_per_s=[round(min(rate), 4), round(max(rate), 4)]); return r
def hot(d): table(d, 'flight.csv', lambda i, x: x.update(thermal='3') if i == 99 else None)
def gap(which):                             # a failed launch sits between F and FN; optionally push one readback across its window
    from datetime import datetime, timedelta
    a, b = clone('gap-'+which+'/TEST-DUSK-F', F), clone('gap-'+which+'/TEST-DUSK-FN', FN); iso = lambda t: t.isoformat(timespec='milliseconds'); T = lambda p: datetime.fromisoformat(get(p)['at'].replace('Z', '+00:00')); s = T(a/'ended.json')+timedelta(seconds=185); x = s+timedelta(seconds=25); shift = x+timedelta(seconds=205)-T(b/'spec.json')
    for n in ('before', 'spec', 'ended', 'after'):
        q = get(b/f'{n}.json'); q['at'] = iso(T(b/f'{n}.json')+shift)
        if 'epoch' in q: q['epoch'] += shift.total_seconds()
        put(b/f'{n}.json', q)
    tk = round(shift.total_seconds()*10**8); fm = lambda v: f'{v//10**8}.{v%10**8:08d}'; vl = lambda t: int(t.replace('.', ''))
    for f in ('flight.csv', 'nora.csv'): table(b, f, lambda i, w: [w.__setitem__(k, fm(vl(w[k])+tk)) for k in ('gpu_start_s', 'gpu_end_s', 'present_s', 'submit_s') if k in w and vl(w[k]) > 0])
    seal(b)
    if which == 'before': q = get(b/'before.json'); q['at'] = iso(x-timedelta(seconds=5)); put(b/'before.json', q)
    if which == 'after': q = get(a/'after.json'); q['at'] = iso(s+timedelta(seconds=5)); put(a/'after.json', q)
    bad = dict(name='failed-mid', spec=sha(b'mid'), at=iso(s), ended=dict(at=iso(x), epoch=datetime.fromisoformat(iso(x)).timestamp()), outcome='failed', snapshot_sha256=None); o = opts(ledger([a, b], [bad]))
    def go():
        for d in (a, b): put(d/'record.json', dict(C['check'](d, **o), hashes=C['hashes'](d)))
        return dict(comparison=D['compare']([a, b], **o)['comparison'])
    return attempt(go)
def job(k):
    if k.startswith('gap_'): return k, gap(k[4:])
    if k == 'outer_hot_ledger_kept': return k, two(k, hot, relock=False)
    if k == 'inner_hot_resealed': return k, two(k, hot)
    if k == 'day_60_60': return k, day()
    if k.startswith('outer_'): return k, two(k, {'outer_swap_ledger_kept': swap, 'outer_nothing_changed': lambda d: None}[k], relock=False)
    return k, two(k, INNER[k])
def light():
    o = opts(get(S/'synthetic-ledger.json')); r = {}; r['e1_sample_pair'] = attempt(lambda: dict(comparison=D['compare']([F, FN], **o)['comparison'])); a, b = clone('miss/TEST-DUSK-F', F), clone('miss/TEST-DUSK-FN', FN); led = ledger([a, b]); from datetime import datetime, timedelta
    t = datetime.fromisoformat(get(b/'spec.json')['at'].replace('Z', '+00:00')); s = (t-timedelta(seconds=40)).isoformat(timespec='milliseconds'); e = t-timedelta(seconds=10); bad = dict(name='aborted-one', spec=sha(b'x'), at=s, ended=dict(at=e.isoformat(timespec='milliseconds'), epoch=e.timestamp()), outcome='failed', snapshot_sha256=None)
    r['failed_start_10s_before_listed'] = attempt(lambda: C['check'](b, **opts(ledger([a, b], [bad]))) and {}); r['same_failed_start_omitted'] = attempt(lambda: C['check'](b, **opts(led)) and {}); r['ledger_edited_seal_kept'] = attempt(lambda: C['check'](b, **dict(opts(ledger([a, b], [bad])), ledger_sha256=K['seal'](led))) and {})
    # near-repeat screen on genuine clocks and on edited copies
    O = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/runs'); val = lambda s: int(s.replace('.', '')); iv = {}
    for n in ('r4-day-F', 'r5-day-F', 'r6-day-F'): f, q = rd(O/n/'data/flight.csv'), rd(O/n/'data/nora.csv'); iv[n] = {c: [val(x[k]) for x in t] for c, k, t in (('submit', 'submit_s', q), ('gpu_start', 'gpu_start_s', f), ('gpu_end', 'gpu_end_s', f))}
    dif = lambda v: [b-a for a, b in zip(v, v[1:])]; mk = lambda v: dict(device={c: dict(intervals_ticks=dif(x), first_tick=x[0], last_tick=x[-1]) for c, x in v.items()}); scr = lambda a, b: attempt(lambda: dict(within_100us=K['similarities']([mk(a), mk(b)])[0]['within_100us']))
    base = iv['r4-day-F']; r['screen_real'] = {a+'|'+b: scr(iv[a], iv[b]) for a, b in combinations(iv, 2)}
    r['screen_copy_one_row_10ns'] = scr(base, {c: [x+(i == 400) for i, x in enumerate(v)] for c, v in base.items()}); r['screen_copy_alternate_rows_2us'] = scr(base, {c: [x+200*(i % 2) for i, x in enumerate(v)] for c, v in base.items()})
    ev = {'submit': 12000, 'gpu_start': 15000, 'gpu_end': 32000}; r['screen_copy_uneven_120_150_320us'] = scr(base, {c: [x+ev[c]*(i % 2) for i, x in enumerate(v)] for c, v in base.items()})
    allr = {}
    for d in sorted(O.iterdir()):
        if (d/'record.json').exists() and get(d/'record.json')['mode'] == 'nora-photos': f, q = rd(d/'data/flight.csv'), rd(d/'data/nora.csv'); allr[d.name] = {c: [val(x[k]) for x in t] for c, k, t in (('submit', 'submit_s', q), ('gpu_start', 'gpu_start_s', f), ('gpu_end', 'gpu_end_s', f))}
    rej = []; top = 0
    for x, y in combinations(allr, 2):
        z = scr(allr[x], allr[y])
        if z['accepted']: top = max(top, max(m/n for m, n in z['within_100us'].values()))
        else: rej.append((x, y, z['reason']))
    r['real_photo_pairs'] = dict(pairs=len(allr)*(len(allr)-1)//2, rejected=rej, highest_share_100us=round(top, 3)); A = V.parents[2]; tele = {}; lag = []
    for p in sorted((A/'device').glob('start-*.json')):
        q = get(p); d = A/'runs'/q['name']; lag.append(K['stamp'](q)-K['stamp'](get(d/'spec.json')))
        if not (d/'data/flight.csv').exists(): continue
        try: K['telemetry']([dict(a, **b) for a, b in zip(rd(d/'data/flight.csv'), rd(d/'data/nora.csv'))], set(), K['bounds'](*(get(d/f'{k}.json') for k in ('before', 'spec', 'ended', 'after')))); tele[q['name']] = 'ok'
        except Exception as x: tele[q['name']] = str(x)
    r['real_231_telemetry'] = tele; r['real_231_spec_to_debit_us'] = [min(lag), max(lag), len(lag)]; ph = {}
    for n in allr:
        d = O/n
        try: K['telemetry']([dict(a, **b) for a, b in zip(rd(d/'data/flight.csv'), rd(d/'data/nora.csv'))], set(), dict(launch_us=K['stamp'](get(d/'spec.json')), ended_us=K['stamp'](get(d/'after.json'))))
        except Exception as x: ph[n] = str(x)
    r['real_photo_telemetry_rejects'] = ph
    corr = lambda a, b: {c: round(float(np.corrcoef(dif(a[c])[60:], dif(b[c])[60:])[0, 1]), 4) for c in a}; near = lambda a, b, t: {c: round(float(np.mean(np.abs(np.array(dif(a[c]))-dif(b[c])) <= t)), 3) for c in a}
    alt = {c: [x+200*(i % 2) for i, x in enumerate(v)] for c, v in base.items()}; r['interval_correlation'] = dict(real={a+'|'+b: corr(iv[a], iv[b]) for a, b in combinations(iv, 2)}, edited_copy=corr(base, alt)); r['share_within_100us'] = dict(real={a+'|'+b: near(iv[a], iv[b], 10000) for a, b in combinations(iv, 2)}, edited_copy=near(base, alt, 10000))
    ok = 0; no = []                       # genuine 221 device words through the new word screen
    for run, per in (('02-GP-d0q1', 0), ('01-GP-d1q1', 1)):
        for p in sorted((G/f'epAE/{run}/data').rglob('*.gp219.json')):
            a = json.loads(p.read_text()); i = a['serial']-61
            if i not in U['ROUTE']: no.append(('off-plan', i)); continue
            try: U['check_words'](N, i, dict(main=dict(globals=a['inputs']['globals']), mirror=dict(globals=a['inputs']['mirror']['globals'])), dict(zip(U['COLUMNS'], U['ROUTE'][i]))); ok += 1
            except ValueError as x: no.append((per, i, str(x)))
    r['device_words_221'] = dict(passed=ok, other=no); same = {}
    for d in sorted(O.iterdir()):
        if (d/'record.json').exists() and get(d/'record.json')['mode'] == 'nora-photos': q = [dict(a, **b) for a, b in zip(rd(d/'data/flight.csv'), rd(d/'data/nora.csv'))]; same[d.name] = sum([q[i+60][k] for k in U['COLUMNS']] != v for i, v in U['ROUTE'].items())
    r['route_columns_vs_21_photo_runs'] = dict(runs=len(same), mismatching={k: v for k, v in same.items() if v}); return 'light', r
def run(k): return light() if k == 'light' else job(k)
if __name__ == '__main__':
    J = ['day_60_60', 'gap_control', 'gap_before', 'gap_after', 'outer_hot_ledger_kept', 'inner_hot_resealed', 'light', 'outer_nothing_changed', 'outer_swap_ledger_kept', *INNER]
    with get_context('fork').Pool(6) as p: R = dict(p.imap_unordered(run, J))
    R = {k: R[k] for k in J}; put(V/'v9.json', R); [print(k, json.dumps(v, ensure_ascii=False)) for k, v in R.items()]
