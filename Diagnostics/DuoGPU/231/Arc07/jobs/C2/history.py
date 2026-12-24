"""Replay archived F406 live flights through upload.py and check against sealed results."""
import csv, json, statistics as st
from pathlib import Path
import upload as u
HERE = Path(__file__).resolve().parent
O = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406')
GROUPS = dict(four1='1-F 2-FR 3-FR 4-F', five4='1-F 2-A 3-A 4-F', six2='1-F 2-FC 3-FC 4-F')
EXTRA = dict(head=(737, 930), tail=(930, 960))   # chosen after seeing the event times: exploratory
rows, noise, summary = [], [], {}
live = sorted(p for p in (O / 'runs').glob('*/data') if json.loads((p / 'nora219.json').read_text())['mode'] == 'nora')
takes = {p.parent.name: t for p, t in zip(live, u.run(live, EXTRA)['takes'])}
assert len(takes) == 18 and all(t['ok'] for t in takes.values())
for name, t in takes.items():
    ref = O / 'results' / (name + '.json')
    if ref.exists():
        r = json.loads(ref.read_text())
        assert abs(r['town_gpu'] - t['windows']['town']['gpu_ms']) < 1e-5 and abs(r['dome_gpu'] - t['windows']['dome']['gpu_ms']) < 1e-5
        assert r['cuts'][0]['uploads'] == t['windows']['full']['uploads'] and r['cuts'][0]['charged_bytes'] == t['windows']['full']['bytes']
    for k in ('town', 'sub', 'dome', 'head', 'tail', 'east'):
        w = t['windows'][k]
        rows.append(dict(take=name, build=t['build'], arm=t['arm'], heat='>'.join(str(h['state']) for h in t['heat']), heat_change_s=t['heat'][-1]['t'] if len(t['heat']) > 1 else '',
            window=k, rows=w['rows'], uploads=w['uploads'], bytes=w['bytes'], zero=w['zero'], events=' '.join(f"{e['t']:.3f}:{e['uploads']}/{e['bytes']}" for e in w['events']),
            pending_rows=w['pending_rows'], prior_uploads=w['prior_uploads'], prior_bytes=w['prior_bytes'], since_upload_ms=round(w['since_upload_ms'], 2), lost=w['lost_drawables'],
            gpu_ms=round(w['gpu_ms'], 5), sum_ms=round(w['sum_ms'], 4), busy_ms=round(w['busy_ms'], 4), twice_ms=round(w['twice_ms'], 4), overlapped=w['overlapped'], pairs=w['pairs']))
total = {}
for g, names in GROUPS.items():
    q = [takes[f'{g}-{n}'] for n in names.split()]
    total[g] = (sum(t['windows']['town']['overlapped'] for t in q), sum(t['windows']['town']['pairs'] for t in q))
    for k in ('town', 'sub', 'head', 'dome', 'east'):
        w = [t['windows'][k] for t in q]
        for metric in ('gpu_ms', 'bins'):
            x = [v['gpu_ms'] if metric == 'gpu_ms' else st.median(b for b in v['bins'] if b is not None) for v in w]
            outer, inner = (x[0] + x[3]) / 2, (x[1] + x[2]) / 2
            noise.append(dict(group=g, window=k, metric=metric, order=' '.join(t['arm'] for t in q), x1=round(x[0], 4), x2=round(x[1], 4), x3=round(x[2], 4), x4=round(x[3], 4),
                inner_minus_outer=round(inner - outer, 4), first_pair=round(x[1] - x[0], 4), last_pair=round(x[2] - x[3], 4), same_outer=round(abs(x[0] - x[3]), 4), same_inner=round(abs(x[1] - x[2]), 4),
                uploads=' '.join(str(v['uploads']) for v in w), both_zero=all(v['zero'] for v in w)))
assert total == dict(four1=(287, 287), five4=(275, 275), six2=(287, 287)), total
for f, data in (('history.csv', rows), ('groups.csv', noise)):
    with (HERE / f).open('w', newline='') as h:
        w = csv.DictWriter(h, data[0].keys()); w.writeheader(); w.writerows(data)
# Fixed replays: upload pattern in the town window, never used as flight timing.
photos = [u.analyse(p) for p in sorted((O / 'runs').glob('*/data')) if p.parent.name not in takes]
sig = {(t['mode'], t['windows']['town']['uploads'], t['windows']['town']['bytes'], t['windows']['town']['pending_rows'], t['total']['bytes']) for t in photos}
print('sealed values and overlap counts match', total)
print('prior at 7.37', {(t['windows']['town']['prior_uploads'], t['windows']['town']['prior_bytes']) for t in takes.values()})
print('events town', [min(e['t'] for t in takes.values() for e in t['windows']['town']['events']), max(e['t'] for t in takes.values() for e in t['windows']['town']['events'])])
print('patterns', {k: sum(tuple((e['uploads'], e['bytes']) for e in t['windows']['town']['events']) == k for t in takes.values()) for k in {tuple((e['uploads'], e['bytes']) for e in t['windows']['town']['events']) for t in takes.values()}})
print('fixed', len(photos), sig)
print('skips after 0s', sum(x['before_t'] >= 0 for t in takes.values() for x in t['lost_drawables']))
print('twice share town', min(t['windows']['town']['twice_ms'] / t['windows']['town']['sum_ms'] for t in takes.values()), max(t['windows']['town']['twice_ms'] / t['windows']['town']['sum_ms'] for t in takes.values()))
print('alloc sub', {t['windows']['sub']['alloc_range'][0] for t in takes.values()} | {t['windows']['sub']['alloc_range'][1] for t in takes.values()})
print('since upload at 7.37', min(t['windows']['sub']['since_upload_ms'] for t in takes.values()), max(t['windows']['sub']['since_upload_ms'] for t in takes.values()))
