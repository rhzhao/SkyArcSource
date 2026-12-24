"""E2 counterexamples against E1 v6 (read-only import of the frozen collector). Fixtures are APFS clones of E1's synthetic TEST-DAY, all still marked synthetic."""
import csv, json, runpy, shutil, subprocess, sys, zlib, hashlib, time
from multiprocessing import get_context
from pathlib import Path
sys.dont_write_bytecode = True
V = Path(__file__).resolve().parent; E = V.parent.parent/'E1'; S = E/'samples/v6'
C = runpy.run_path(str(E/'collect232.py')); B = json.loads((S/'SYNTHETIC-ONLY-BUNDLE.json').read_text())
sha = lambda b: hashlib.sha256(b).hexdigest()
OPT = dict(bundle=B, validator=S/'duo-nora.py', validator_sha256=sha((S/'duo-nora.py').read_bytes()))
put = lambda p, o: p.write_text(json.dumps(o, sort_keys=True, indent=2))
get = lambda p: json.loads(p.read_text())
def clone(name, src='TEST-DAY'):
    d = V/'tmp'/name
    if d.exists(): shutil.rmtree(d)
    subprocess.run(['cp', '-cR', str(S/src), str(d)], check=True); (d/'record.json').unlink(); return d
def rows(d, f):
    p = d/'data/capture232.jsonl'; r = [json.loads(x) for x in p.read_text().splitlines()]
    for x in r: f(x)
    p.write_text(''.join(json.dumps(x, separators=(',', ':'))+'\n' for x in r))
def seal(d):
    a = get(d/'data/nora219.json')
    for k in a['files_crc32']:
        b = (d/'data'/k).read_bytes(); a['files_crc32'][k] = f'{zlib.crc32(b):08x}'
        if 'files_sha256' in a: a['files_sha256'][k] = sha(b)
    put(d/'data/nora219.json', a)
def relabel(d, label):
    old = get(d/'spec.json')['label']
    for f in ('spec.json', 'launch.log', 'data/nora219.json', 'data/capture232.jsonl'):
        p = d/f; p.write_text(p.read_text().replace(old, label))
def record(d): put(d/'record.json', dict(**C['check'](d, **OPT), hashes=C['hashes'](d)))
def both(x, f): [f(x['binding'][k]) for k in ('main', 'mirror')]
def control(d): pass
def bad_control(d): rows(d, lambda x: x.update(clock_bits=x['clock_bits']+1) if x['index'] == 250 else None)
def no_mirror_city(d): rows(d, lambda x: x['binding'].update(draws_mirror=[]))
def no_base_city(d): rows(d, lambda x: x['binding'].update(draws_main=[q for q in x['binding']['draws_main'] if q[0]]))
def wrong_sun(d):
    def f(v): v['globals'][88:91] = [0, 0, 0]; v['globals'][48:64] = [0]*16
    rows(d, lambda x: both(x, f))
def no_traffic(d): rows(d, lambda x: x['binding'].update(vehicles=[], fine=[]))
def swapped_images(d):
    m = d/'data/Motion'; a, b = m/'frame-0229.png', m/'frame-0230.png'; x, y = a.read_bytes(), b.read_bytes(); a.write_bytes(y); b.write_bytes(x)
    r = {q['index']: q['rgba_crc32'] for q in map(json.loads, (d/'data/capture232.jsonl').read_text().splitlines())}
    rows(d, lambda q: q.update(rgba_crc32=r[{229: 230, 230: 229}[q['index']]]) if q['index'] in (229, 230) else None)
def lost_drawable(d):
    p = d/'data/flight.csv'; L = p.read_text().splitlines(); k = L[0].split(',').index('skips')
    for n in (300, 540): q = L[n].split(','); q[k] = '3'; L[n] = ','.join(q)
    p.write_text('\n'.join(L)+'\n')
def stale_end(d):
    put(d/'ended.json', dict(at='2020-01-01', epoch=1577836800.0, synthetic=True))
    for f, t in (('before.json', '2026-12-21T09:00:00-08:00'), ('after.json', '2026-12-21T08:00:00-08:00')): a = get(d/f); a['at'] = t; put(d/f, a)
def swap_no_crc(d):
    m = d/'data/Motion'; a, b = m/'frame-0229.png', m/'frame-0230.png'; x, y = a.read_bytes(), b.read_bytes(); a.write_bytes(y); b.write_bytes(x)
def one_mirror_page_size(d): rows(d, lambda x: x['binding']['mirror']['pages'][3].__setitem__(2, x['binding']['mirror']['pages'][3][2]+2) if x['index'] == 518 else None)
SINGLE = [control, bad_control, swap_no_crc, one_mirror_page_size, no_mirror_city, no_base_city, wrong_sun, no_traffic, swapped_images, lost_drawable, stale_end]
def single(i):
    f = SINGLE[i]; d = clone('x-'+f.__name__); f(d); seal(d); t = time.time(); base = get(S/'TEST-DAY/record.json')['hashes']; now = C['hashes'](d); changed = sorted(k for k in now if now[k] != base[k])
    try: r = C['check'](d, **OPT); out = dict(accepted=True, exclude=r['exclude'], main=r['capture232']['frames'][0]['main'], mirror=r['capture232']['frames'][0]['mirror'])
    except Exception as e: out = dict(accepted=False, reason=str(e))
    return f.__name__, dict(out, changed_files=changed, seconds=round(time.time()-t, 1))
def group(kind):
    """compare() sequences."""
    K = runpy.run_path(str(E/'compare232.py')); t = time.time()
    a = clone(kind+'-F'); n = clone(kind+'-FN', 'TEST-DAY-FN'); b = clone(kind+'-F2')
    relabel(b, 'ArcF232-F-E2-COPY')                       # same flight, only a new label
    ep = dict(copied_F=(1., 2., 3.), reversed_time=(3., 2., 1.))[kind]
    for d, e in zip((a, n, b), ep): put(d/'ended.json', dict(at='TEST', epoch=e, synthetic=True))
    for d in (a, n, b): seal(d); record(d)
    try: r = K['compare']([a, n, b], **OPT); out = dict(accepted=True, comparison=r['comparison'], repeat_F_checked=r['repeat_F_checked'])
    except Exception as e: out = dict(accepted=False, reason=str(e))
    col = lambda d: [(q['present_s'], q['gpu_start_s'], q['gpu_end_s']) for q in csv.DictReader(open(d/'data/flight.csv'))]
    return kind, dict(out, identical_gpu_timestamps=col(a) == col(b), seconds=round(time.time()-t, 1))
def job(j): return single(j) if isinstance(j, int) else group(j)
if __name__ == '__main__':
    with get_context('fork').Pool(5) as p: R = dict(p.map(job, ['copied_F', 'reversed_time', *range(len(SINGLE))], 1))
    put(V/'probe.json', R); [print(k, json.dumps(v)) for k, v in R.items()]
