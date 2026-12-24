"""Focused supplement for clean isolated edge cases in E1 v9 review."""
from copy import deepcopy
from pathlib import Path
import json, runpy, shutil, zlib, hashlib

D = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07')
V7, V8, V9 = D / 'jobs/E1/v7', D / 'jobs/E1/v8', D / 'jobs/E1/v9'
OUT = D / 'review/e1-v9-neon'
WORK = OUT / 'tmp/extra_work'
if WORK.exists():
    shutil.rmtree(WORK)
WORK.mkdir(parents=True)

col9 = runpy.run_path(str(V9 / 'collect232.py'))
cmp9 = runpy.run_path(str(V9 / 'compare232.py'))
C9, U9 = col9['CLOCK'], col9['UNIFORM']
S7 = V7 / 'samples/v7'
N7 = col9['pinned'](S7 / 'duo-nora.py', col9['VALIDATOR_SHA'], 'FN')
BUNDLE = N7['strict232']((S7 / 'SYNTHETIC-ONLY-BUNDLE.json').read_text())
LEDGER_V8 = N7['strict232']((V8 / 'samples/synthetic-ledger.json').read_text())

def read_json(p): return N7['strict232'](p.read_text())
def write_json(p, o): p.write_text(json.dumps(o, sort_keys=True, indent=2, allow_nan=False) + '\n')
def sha_file(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def opts(entries):
    return dict(bundle=BUNDLE, approved_bundle_sha256=col9['TEST_BUNDLE_SHA'],
                validator=S7 / 'duo-nora.py', validator_sha256=col9['VALIDATOR_SHA'],
                expected_pin='0' * 64, debits=entries, ledger_sha256=C9['seal'](entries))
def reseal_inner(folder):
    data = folder / 'data'; app_p = data / 'nora219.json'; app = read_json(app_p)
    for k in list(app['files_crc32']):
        raw = (data / k).read_bytes()
        app['files_crc32'][k] = f'{zlib.crc32(raw):08x}'
        if 'files_sha256' in app: app['files_sha256'][k] = hashlib.sha256(raw).hexdigest()
    write_json(app_p, app)
    log_p = folder / 'launch.log'; lines = log_p.read_text().splitlines()
    marker = 'Duo232 manifest run=' + app['run'] + ' sha256=' + sha_file(app_p)
    log_p.write_text('\n'.join(marker if x.startswith('Duo232 manifest') else x for x in lines) + '\n')
def update_led(entries, folder):
    out = deepcopy(entries)
    item = next(x for x in out if x['name'] == folder.name)
    item['spec'] = sha_file(folder / 'spec.json')
    item['snapshot_sha256'] = C9['seal'](col9['hashes'](folder))
    return out
def cap(fn):
    try:
        v = fn()
        return {'status': 'ok', 'comparison': v.get('comparison') if isinstance(v, dict) else None}
    except Exception as exc:
        return {'status': 'error', 'type': type(exc).__name__, 'msg': str(exc)}

res = {}
# 1. Clean Excluded232 (with valid excluded record.json) passed into compare232.compare
f_th = WORK / 'th/TEST-DUSK-F'
shutil.copytree(V9 / 'samples/TEST-DUSK-F', f_th, ignore=shutil.ignore_patterns('record.json'))
import csv
with (f_th / 'data/flight.csv').open() as f:
    rows = list(csv.DictReader(f, strict=True))
rows[99]['thermal'] = '3'
with (f_th / 'data/flight.csv').open('w', newline='') as f:
    w = csv.DictWriter(f, rows[0], lineterminator='\n'); w.writeheader(); w.writerows(rows)
reseal_inner(f_th)
led_th = update_led(LEDGER_V8, f_th)
try:
    col9['check'](f_th, **opts(led_th))
    raise AssertionError('expected Excluded232')
except col9['Excluded232'] as e:
    write_json(f_th / 'record.json', dict(e.result, hashes=col9['hashes'](f_th)))
# Re-seal FN against led_th so FN's prefix_sha256 matches led_th
f_fn = WORK / 'th/TEST-DUSK-FN'
shutil.copytree(V9 / 'samples/TEST-DUSK-FN', f_fn, ignore=shutil.ignore_patterns('record.json'))
r_fn = col9['check'](f_fn, **opts(led_th))
write_json(f_fn / 'record.json', dict(r_fn, hashes=col9['hashes'](f_fn)))
res['clean_excluded_into_compare'] = cap(lambda: cmp9['compare']([f_th, f_fn], **opts(led_th)))

# 2. Single-run -60kg fuel mismatch cleanly sealed under matching ledger -> rejected by binding_sha256
f_m60 = WORK / 'm60/TEST-DUSK-FN'
shutil.copytree(V9 / 'samples/TEST-DUSK-FN', f_m60, ignore=shutil.ignore_patterns('record.json'))
lines = [N7['strict232'](x) for x in (f_m60 / 'data/capture232.jsonl').read_text().splitlines()]
for item in lines:
    for vw in ('main', 'mirror'):
        g = item['binding'][vw]['globals']
        u = N7['floats232'](g, 192)
        nf = U9['f32'](u[155] - 60.0); nt = U9['f32'](u[158] - 60.0)
        g[155] = U9['bit'](nf); g[142] = U9['bit'](nf / 8200.0); g[158] = U9['bit'](nt)
(f_m60 / 'data/capture232.jsonl').write_text(''.join(json.dumps(x, separators=(',', ':'), allow_nan=False) + '\n' for x in lines))
reseal_inner(f_m60)
led_m60 = update_led(LEDGER_V8, f_m60)
r_m60 = col9['check'](f_m60, **opts(led_m60))
write_json(f_m60 / 'record.json', dict(r_m60, hashes=col9['hashes'](f_m60)))
res['clean_one_run_minus60kg_compare'] = cap(lambda: cmp9['compare']([V9 / 'samples/TEST-DUSK-F', f_m60], **opts(led_m60)))

# 3. Heat mismatch between F (heat=[1]) and FN (heat=[0]) -> Unmatched heat
f_h0 = WORK / 'h0/TEST-DUSK-FN'
shutil.copytree(V9 / 'samples/TEST-DUSK-FN', f_h0, ignore=shutil.ignore_patterns('record.json'))
with (f_h0 / 'data/flight.csv').open() as f:
    rows = list(csv.DictReader(f, strict=True))
for row in rows: row['thermal'] = '0'
with (f_h0 / 'data/flight.csv').open('w', newline='') as f:
    w = csv.DictWriter(f, rows[0], lineterminator='\n'); w.writeheader(); w.writerows(rows)
app = read_json(f_h0 / 'data/nora219.json'); app['end_thermal'] = 0; write_json(f_h0 / 'data/nora219.json', app)
reseal_inner(f_h0)
led_h0 = update_led(LEDGER_V8, f_h0)
r_h0 = col9['check'](f_h0, **opts(led_h0))
write_json(f_h0 / 'record.json', dict(r_h0, hashes=col9['hashes'](f_h0)))
res['heat_mismatch_compare'] = cap(lambda: cmp9['compare']([V9 / 'samples/TEST-DUSK-F', f_h0], **opts(led_h0)))

# 4. Battery mismatch between F (battery=[3]) and FN (battery=[2]) -> Unmatched battery
f_b2 = WORK / 'b2/TEST-DUSK-FN'
shutil.copytree(V9 / 'samples/TEST-DUSK-FN', f_b2, ignore=shutil.ignore_patterns('record.json'))
with (f_b2 / 'data/nora.csv').open() as f:
    rows = list(csv.DictReader(f, strict=True))
for row in rows: row['battery_state'] = '2'
with (f_b2 / 'data/nora.csv').open('w', newline='') as f:
    w = csv.DictWriter(f, rows[0], lineterminator='\n'); w.writeheader(); w.writerows(rows)
app = read_json(f_b2 / 'data/nora219.json'); app['end_battery_state'] = 2; write_json(f_b2 / 'data/nora219.json', app)
reseal_inner(f_b2)
led_b2 = update_led(LEDGER_V8, f_b2)
r_b2 = col9['check'](f_b2, **opts(led_b2))
write_json(f_b2 / 'record.json', dict(r_b2, hashes=col9['hashes'](f_b2)))
res['battery_mismatch_compare'] = cap(lambda: cmp9['compare']([V9 / 'samples/TEST-DUSK-F', f_b2], **opts(led_b2)))

# 5. Prefix-sha256 coupling check: modifying entry 0 in ledger invalidates entry 1's old record.json!
res['prefix_sha256_invalidates_later_receipt'] = cap(lambda: col9['extra'](V9 / 'samples/TEST-DUSK-FN', **opts(led_th)))

shutil.rmtree(WORK)
write_json(OUT / 'verify_v9_extra_results.json', res)
print(json.dumps(res, indent=2))
