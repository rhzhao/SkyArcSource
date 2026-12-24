"""Genuine 221 device uniforms through v7's per-frame binding check; swap with the original launch manifest kept; how alike are real repeat clocks?"""
import copy, csv, json, runpy, sys
from itertools import combinations
from pathlib import Path
sys.dont_write_bytecode = True; V = Path(__file__).resolve().parent; sys.path.insert(0, str(V)); import probe as p
S = p.S; N = runpy.run_path(str(S/'duo-nora.py')); G = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/frames/b221/images'); out = {'device_uniforms': {}}
for run, per, fx in (('02-GP-d0q1', 0, 'TEST-DAY'), ('01-GP-d1q1', 1, 'TEST-DUSK')):
    d = S/fx; rec = {x['index']: x['binding'] for x in map(json.loads, (d/'data/capture232.jsonl').read_text().splitlines())}; rows = [dict(a, **b) for a, b in zip(csv.DictReader(open(d/'data/flight.csv')), csv.DictReader(open(d/'data/nora.csv')))]
    tiles = {x.split(' t=')[1].split()[0]: x for x in (d/'launch.log').read_text().splitlines() if x.startswith('S07Tiles')}; app = json.loads((d/'data/nora219.json').read_text())
    for k, i in enumerate((150, 264, 429, 504, 549), 1):
        g = json.loads((G/f'epAE/{run}/data/Nora-{k:02}.gp219.json').read_text())['inputs']; b = copy.deepcopy(rec[i]); b['main']['globals'] = g['globals']; b['mirror']['globals'] = g['mirror']['globals']; row = rows[i+60]
        try: N['binding232'](b, dict(arm='F', period=per), app, i, i+61, row, tiles[row['t']], {}); out['device_uniforms'][f'{per}/{k}'] = 'accepted'
        except ValueError as e: out['device_uniforms'][f'{per}/{k}'] = str(e)
d = p.clone('s-swap_manifest_kept', 'TEST-DAY'); log = (d/'launch.log').read_text(); p.swap(d, True); p.seal(d); (d/'launch.log').write_text(log)
try: p.C['check'](d, **p.OPT); out['swap_manifest_kept'] = 'accepted'
except Exception as e: out['swap_manifest_kept'] = str(e)
O = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/runs'); rel = {}
for r in ('r4-day-F', 'r5-day-F', 'r6-day-F'): t = [int(x['submit_s'].replace('.', '')) for x in csv.DictReader(open(O/r/'data/nora.csv'))]; rel[r] = [b-a for a, b in zip(t, t[1:])]
out['real_repeat_intervals'] = {f'{a}|{b}': dict(intervals=len(rel[a]), within_1us=sum(abs(x-y) <= 100 for x, y in zip(rel[a], rel[b]))) for a, b in combinations(rel, 2)}
(V/'extra.json').write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))
