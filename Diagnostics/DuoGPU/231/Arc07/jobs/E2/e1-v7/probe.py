"""E2: the v6 false accepts replayed on v7, plus new ones. APFS clones of E1's synthetic fixtures, fully re-sealed (CRC, SHA, launch manifest). E1 code is imported read-only."""
import csv, hashlib, json, runpy, shutil, subprocess, sys, zlib
from datetime import datetime, timedelta
from multiprocessing import get_context
from pathlib import Path
sys.dont_write_bytecode = True
V = Path(__file__).resolve().parent; E = V.parent.parent/'E1/v7'; S = E/'samples/v7'
C = runpy.run_path(str(E/'collect232.py')); B = json.loads((S/'SYNTHETIC-ONLY-BUNDLE.json').read_text()); sha = lambda b: hashlib.sha256(b).hexdigest()
OPT = dict(bundle=B, expected_pin='0'*64, validator=S/'duo-nora.py', validator_sha256=sha((S/'duo-nora.py').read_bytes()))
get = lambda p: json.loads(p.read_text()); put = lambda p, o: p.write_text(json.dumps(o, sort_keys=True, indent=2))
def clone(name, src):
    d = V/'tmp'/name
    if d.exists(): shutil.rmtree(d)
    subprocess.run(['cp', '-cR', str(S/src), str(d)], check=True); (d/'record.json').unlink(); return d
def rows(d, f):
    p = d/'data/capture232.jsonl'; r = [json.loads(x) for x in p.read_text().splitlines()]; [f(x) for x in r]; p.write_text(''.join(json.dumps(x, separators=(',', ':'))+'\n' for x in r))
def table(d, name, f):
    p = d/'data'/name; q = list(csv.DictReader(p.open())); [f(i, x) for i, x in enumerate(q)]
    with p.open('w', newline='') as o: w = csv.DictWriter(o, q[0], lineterminator='\n'); w.writeheader(); w.writerows(q)
def seal(d):
    a = get(d/'data/nora219.json'); old = sha((d/'data/nora219.json').read_bytes())
    for k in a['files_crc32']: b = (d/'data'/k).read_bytes(); a['files_crc32'][k] = f'{zlib.crc32(b):08x}'; a['files_sha256'][k] = sha(b)
    put(d/'data/nora219.json', a); L = d/'launch.log'; t = L.read_text(); assert old in t; L.write_text(t.replace(old, sha((d/'data/nora219.json').read_bytes())))
def record(d): put(d/'record.json', dict(**C['check'](d, **OPT), hashes=C['hashes'](d)))
def relabel(d, new):
    old = get(d/'spec.json')['label']; m = d/'data/nora219.json'; h = sha(m.read_bytes())
    for f in ('spec.json', 'data/nora219.json', 'data/capture232.jsonl', 'launch.log'): (d/f).write_text((d/f).read_text().replace(old, new))
    L = d/'launch.log'; L.write_text(L.read_text().replace(h, sha(m.read_bytes())))
def move(d, sec, jitter=0):                 # shift device and wall clocks together, optionally move one row by 10 ns per stream
    T = round(sec*10**8); fmt = lambda n: f'{n//10**8}.{n%10**8:08d}'; val = lambda s: int(s.replace('.', ''))
    def f(i, x):
        for k in ('gpu_start_s', 'gpu_end_s', 'present_s', 'submit_s'):
            if k in x and val(x[k]) > 0: x[k] = fmt(val(x[k])+T+(jitter if i == 400 and k != 'present_s' else 0))
    table(d, 'flight.csv', f); table(d, 'nora.csv', f)
    for n in ('before', 'spec', 'ended', 'after'):
        q = get(d/f'{n}.json'); q['at'] = (datetime.fromisoformat(q['at'])+timedelta(seconds=sec)).isoformat(timespec='milliseconds')
        if 'epoch' in q: q['epoch'] += sec
        put(d/f'{n}.json', q)
both = lambda x, f: [f(x['binding'][k]) for k in ('main', 'mirror')]
def slots(d, ks, v):
    def f(m):
        for k in ks: m['globals'][k] = v
    rows(d, lambda x: both(x, f))
def swap(d, crc):
    m = d/'data/Motion'; a, b = m/'frame-0229.png', m/'frame-0230.png'; x, y = a.read_bytes(), b.read_bytes(); a.write_bytes(y); b.write_bytes(x)
    if crc:
        r = {q['index']: q['rgba_crc32'] for q in map(json.loads, (d/'data/capture232.jsonl').read_text().splitlines())}
        rows(d, lambda q: q.update(rgba_crc32=r[{229: 230, 230: 229}[q['index']]]) if q['index'] in (229, 230) else None)
def skip(d, serial, n): table(d, 'flight.csv', lambda i, x: x.update(skips=str(n)) if i == serial-1 else None)
def stale(d): q = get(d/'ended.json'); q.update(at='2020-01-01T00:00:00.000-08:00', epoch=1577865600.0); put(d/'ended.json', q)
F32 = lambda v: __import__('struct').unpack('<I', __import__('struct').pack('<f', v))[0]
SINGLE = dict(control=lambda d: None,
 old_no_mirror_city=lambda d: rows(d, lambda x: x['binding'].update(draws_mirror=[])), old_no_base_city=lambda d: rows(d, lambda x: x['binding'].update(draws_main=[q for q in x['binding']['draws_main'] if q[0]])),
 old_no_traffic=lambda d: rows(d, lambda x: x['binding'].update(vehicles=[])), old_no_fine=lambda d: rows(d, lambda x: x['binding'].update(fine=[])), old_zero_sun_light=lambda d: slots(d, [*range(48, 80), 88, 89, 90, *range(188, 192)], 0),
 old_lost_drawable=lambda d: (skip(d, 300, 3), skip(d, 540, 3)), old_stale_end=stale, old_swap_all_but_manifest_ok=lambda d: swap(d, True), swap_without_crc=lambda d: swap(d, False),
 last_frame_mirror_gap=lambda d: rows(d, lambda x: x['binding']['draws_mirror'].pop() if x['index'] == 518 else None), last_frame_base_shift=lambda d: rows(d, lambda x: x['binding']['draws_main'][0].__setitem__(4, x['binding']['draws_main'][0][4]-3) if x['index'] == 549 else None),
 one_formal_uncaptured_skip=lambda d: skip(d, 250, 1), lead_skips_only=lambda d: skip(d, 30, 50),
 pulse_cloud_shock=lambda d: slots(d, range(160, 164), F32(1.)), gear_controls_power=lambda d: slots(d, [*range(92, 95), *range(104, 112)], F32(1.)), pavement_field=lambda d: slots(d, range(120, 132), F32(777.)), cloud_drift=lambda d: slots(d, [174, 175], F32(5.)), parallel_field=lambda d: slots(d, range(184, 188), F32(5.)))
def single(k):
    d = clone('s-'+k, 'TEST-DAY'); SINGLE[k](d); seal(d); base = get(S/'TEST-DAY/record.json')['hashes']; now = C['hashes'](d); ch = sorted(x for x in now if now[x] != base[x])
    try: r = C['check'](d, **OPT); o = dict(accepted=True, exclude=r['exclude'], skips=r['chronology']['drawables']['all']['skips'])
    except Exception as e: o = dict(accepted=False, reason=str(e)[:150])
    return k, dict(o, changed=ch)
first = lambda d: int(next(csv.DictReader((d/'data/nora.csv').open()))['submit_s'].replace('.', ''))/1e8
def group(k):
    D = runpy.run_path(str(E/'compare232.py')); a, n, b = clone(k+'-F', 'TEST-DAY'), clone(k+'-FN', 'TEST-DAY-FN'), clone(k+'-F2', 'TEST-DAY' if 'copy' in k else 'TEST-DAY-F2')
    if 'copy' in k: relabel(b, 'ArcF232-F-E2-COPY')
    if k != 'g_plain_copy' and 'copy' in k: move(b, round(first(S/'TEST-DAY-F2')-first(S/'TEST-DAY')), {'g_shifted_copy': 0, 'g_shifted_copy_10ns': 1}[k])
    order = [b, n, a] if k == 'g_reversed' else [a, n, b]
    try:
        for d in (a, n, b): seal(d); record(d)
        r = D['compare'](order, **OPT); o = dict(accepted=True, comparison=r['comparison'], repeat=r['repeat_F_checked'], authenticated=r['device_repeat_authenticated'])
    except Exception as e: o = dict(accepted=False, reason=str(e)[:150])
    return k, o
def job(k): return group(k) if k.startswith('g_') else single(k)
if __name__ == '__main__':
    J = ['g_control', 'g_plain_copy', 'g_shifted_copy', 'g_shifted_copy_10ns', 'g_reversed', *SINGLE]
    with get_context('fork').Pool(6) as p: R = dict(p.imap_unordered(job, J))
    R = {k: R[k] for k in J}; put(V/'probe.json', R); [print(k, json.dumps(v)) for k, v in R.items()]
