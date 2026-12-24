"""E1/close: only what is new. Raw controller times and the ledger arithmetic recomputed here; frozen v9 run once on the overlap samples; my own count corrected from the archive CSVs."""
import csv, json, runpy, sys
from datetime import datetime, timezone
from pathlib import Path
sys.dont_write_bytecode = True; V = Path(__file__).resolve().parent; J = V.parents[1]; C = J/'E1/close/chain'; get = lambda p: json.loads(Path(p).read_text()); us = lambda p: round((datetime.fromisoformat(get(p)['at'].replace('Z', '+00:00'))-datetime(1970, 1, 1, tzinfo=timezone.utc)).total_seconds()*10**6); out = {}
for c in sorted(d for d in C.iterdir() if (d/'ledger.json').exists() and (d/'observations.json').exists()):
    led = get(c/'ledger.json'); led = led if isinstance(led, list) else led['entries']; have = {i+1: c/e['name'] for i, e in enumerate(led) if (c/e['name']/'before.json').exists()}; mine = {}
    for i in range(1, len(led)):
        if i in have and i+1 in have: mine[f'{i}-{i+1}'] = us(have[i+1]/'before.json')-us(have[i]/'after.json')
    o = get(c/'observations.json'); theirs = {f"{e['left']}-{e['right']}": e['readback_gap_us'] for e in o['edges'] if e['readback_gap_us'] is not None}; out[c.name] = dict(starts=len(led), outcomes=[e['outcome'] for e in led], selected=o['selected'], readback_gap_us=mine, same_as_theirs=mine == theirs, alerts=[a['code'] for a in o['alerts']], gate=o['gate'], timing=o['grant_timing'])
K = runpy.run_path(str(J/'E1/v9/compare232.py')); S7 = J/'E1/v7/samples/v7'; G = K['COLLECT']; run = {}
for name, pick in (('b2-prior-overlap', ('TEST-DUSK-F', 'TEST-DUSK-FN')), ('b3-complete-middle', ('TEST-DUSK-F', 'TEST-DUSK-FN')), ('b3-complete-middle', ('TEST-DUSK-F', 'TEST-DUSK-FN-MID'))):
    led = get(C/name/'ledger.json'); led = led if isinstance(led, list) else led['entries']
    try: r = K['compare']([C/name/p for p in pick], bundle=get(S7/'SYNTHETIC-ONLY-BUNDLE.json'), approved_bundle_sha256=G['TEST_BUNDLE_SHA'], validator=S7/'duo-nora.py', validator_sha256=G['VALIDATOR_SHA'], expected_pin='0'*64, debits=led, ledger_sha256=G['CLOCK']['seal'](led)); run[name+':'+pick[1]] = dict(accepted=True, comparison=r['comparison'], differing=[(f['serial'], f['nonzero_pixels']) for p in r['pairs'] for f in p['frames'] if f['nonzero_pixels']])
    except Exception as e: run[name+':'+pick[1]] = dict(accepted=False, reason=str(e)[:160])
out['frozen_v9'] = run
O = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/runs/r4-day-F/data'); col = lambda f, k: [int(r[k].replace('.', '')) for r in csv.DictReader(open(O/f))]; t = dict(submit=col('nora.csv', 'submit_s'), start=col('flight.csv', 'gpu_start_s'), end=col('flight.csv', 'gpu_end_s')); add = dict(submit=12000, start=15000, end=32000); u = {k: [x+add[k]*(i % 2) for i, x in enumerate(v)] for k, v in t.items()}; d = lambda v: [b-a for a, b in zip(v, v[1:])]
out['my_uneven_copy'] = dict(within_100us={k: sum(abs(a-b) <= 10000 for a, b in zip(d(t[k]), d(u[k]))) for k in t}, intervals=len(d(t['submit'])), equal_gpu_duration=sum(b-a == y-x for a, b, x, y in zip(t['start'], t['end'], u['start'], u['end'])), rows=len(t['start']))
(V/'close.json').write_text(json.dumps(out, indent=1)); [print(k, json.dumps(v)) for k, v in out.items()]
