"""C2 r3: raw 231 takes 01-09, uploads / evictions / streaming / conditions. Offline, read-only inputs.
Reads only runs/0N-*/data, spec, before/after, record/exception. No controller analysis, no E2.
Eviction is inferred from drops of allocated_bytes (device-wide), never from tile ids, which are not logged."""
import csv, json, statistics as st, sys
from datetime import datetime
from itertools import combinations
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import upload as u
D = HERE.parents[2]
O = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU/228/F406/runs')
WIN = dict(town=(737, 960), sub=(737, 860), dome=(860, 960), east=(1630, 1730))

def read(data):
    f, n = (list(csv.DictReader((data / k).open())) for k in ('flight.csv', 'nora.csv'))
    return [dict(t=u.tick(a['t']), up=int(b['uploads']), size=int(b['charged_bytes']), s=int(a['streaming']), alloc=int(a['allocated_bytes']),
        x=float(a['x']), p=[a[k] for k in 'xyz'], enc=float(a['encode_ms']), heat=int(a['thermal']), bat=int(b['battery_state']), shown=b['displayed'] == '1') for a, b in zip(f, n)]

def phase(rows):
    """First frame that starts the old-town swap, and the resulting upload pattern."""
    i = next(i for i, r in enumerate(rows) if r['t'] > 92 * 10**7 and r['s'])
    q = [r for r in rows if 92 * 10**7 < r['t'] < 96 * 10**7]
    assert not rows[i - 1]['s'], 'swap already pending before the search start'
    drops = [(b['t'] / u.HZ, b['alloc'] - a['alloc']) for a, b in zip(rows, rows[1:]) if 92 * 10**7 < b['t'] < 96 * 10**7 and b['alloc'] < a['alloc']]
    arrive = next(r['t'] for r in q if r['up'])
    after, before = (next(r['alloc'] for r in rows if r['t'] >= t * 10**7) for t in (97, 90))
    return dict(first_t=rows[i]['t'] / u.HZ, first_x=rows[i]['x'], prev_x=rows[i - 1]['x'], uploads=sum(r['up'] for r in q), bytes=sum(r['size'] for r in q),
        evict_steps=len(drops), evicted_alloc=-sum(v for _, v in drops), gap_ms=round(arrive / u.MS - drops[0][0] * 1000, 2), net_alloc=after - before)

def pending(rows, lo, hi):
    """New 0-to-1 starts inside [lo,hi), apart from a pending state carried in from the row before.
    carried is None when the first row has no predecessor and is pending: its start is unknown."""
    i = next(i for i, r in enumerate(rows) if r['t'] >= lo)
    starts = [b['t'] for a, b in zip(rows[i - 1:] if i else rows, rows[i:] if i else rows[1:]) if b['t'] < hi and b['s'] and not a['s']]
    carried = False if not rows[i]['s'] else (bool(rows[i - 1]['s']) if i else None)
    return starts, carried

def when(p): return datetime.fromisoformat(json.loads(p.read_text())['at'])
def write(name, rows):
    with (HERE / name).open('w', newline='') as f:
        w = csv.DictWriter(f, rows[0].keys()); w.writeheader(); w.writerows(rows)

runs = sorted((D / 'runs').glob('0[1-9]-*'))
assert len(runs) == 9
takes, table, cond, phases, last = {}, [], [], [], None
for d in runs:
    a, rows = u.analyse(d / 'data'), read(d / 'data')
    takes[d.name] = a
    spec = json.loads((d / 'spec.json').read_text())
    ex = d / 'exception.json'
    start = when(d / 'spec.json')
    cond.append(dict(take=d.name, ablate=spec['ablate'], start=start.strftime('%H:%M:%S'), idle_since_previous_end_s=round((start - last).total_seconds(), 1) if last else '',
        accepted=(d / 'record.json').exists(), reason=json.loads(ex.read_text())['reason'] if ex.exists() else '', heat=' '.join(f"{h['t']:.2f}s={h['state']}" for h in a['heat']), end_thermal=a['end']['thermal'], end_battery=a['end']['battery_state'], end_low_power=a['end']['low_power'], warnings='; '.join(a['warnings']),
        battery=' '.join(map(str, a['battery'])), connection=a['before']['connection'], rows=len(rows), lost_after_0=sum(x['n'] for x in a['lost_drawables'] if x['before_t'] >= 0), undisplayed_after_0=sum(not r['shown'] for r in rows if r['t'] >= 0)))
    last = when(d / 'ended.json')
    phases.append(dict(set='231', take=d.name, **phase(rows)))
    for k, (lo, hi) in WIN.items():
        lo, hi = lo * 10**6, hi * 10**6
        q = [r for r in rows if lo <= r['t'] < hi]; w = a['windows'][k]
        i = rows.index(q[0]); chain = rows[i - 1:i + len(q)]
        starts, carried = pending(rows, lo, hi)
        drops = [(b['t'] / u.HZ, p['alloc'] - b['alloc']) for p, b in zip(chain, chain[1:]) if b['alloc'] < p['alloc']]
        ev = w['events']; ups = {e['serial'] for e in ev}
        enc = [r['enc'] for r in q if not r['up']]; enc_up = [r['enc'] for r in q if r['up']]
        table.append(dict(take=d.name, accepted=cond[-1]['accepted'], window=k, prior_uploads=w['prior_uploads'], prior_bytes=w['prior_bytes'],
            prior_event_frames=sum(1 for r in rows if r['up'] and r['t'] < lo), uploads=w['uploads'], bytes=w['bytes'], zero=w['zero'], lost_drawables=w['lost_drawables'],
            groups=' '.join(f"{e['t']:.3f}:{e['uploads']}/{e['bytes']}" for e in ev), evictions=' '.join(f'{t:.3f}:{b}' for t, b in drops), evicted_alloc=sum(b for _, b in drops),
            alloc_at_start=q[0]['alloc'], alloc_at_end=q[-1]['alloc'], pending_rows=w['pending_rows'], pending_starts=' '.join(f'{t / u.HZ:.3f}' for t in starts), pending_carried_in=carried,
            since_upload_ms=round(w['since_upload_ms'], 1), heat=' '.join(map(str, w['heat'])), battery=' '.join(map(str, sorted({r['bat'] for r in q}))),
            rows=len(q), displayed=sum(r['shown'] for r in q), bin_rows=' '.join(map(str, w['bin_rows'])), empty_bins=sum(not n for n in w['bin_rows']),
            first_offset_ms=round((q[0]['t'] - lo) / u.MS, 2), end_offset_ms=round((hi - q[-1]['t']) / u.MS, 2), max_step_ms=round(max(b['t'] - p['t'] for p, b in zip(chain, chain[1:])) / u.MS, 2),
            pose_first=' '.join(q[0]['p']), pose_last=' '.join(q[-1]['p']), encode_other_median_ms=round(st.median(enc), 4), encode_other_rows=len(enc), encode_upload_ms=' '.join(f'{v:.3f}' for v in enc_up)))
for p in sorted(O.glob('*/data')):
    if json.loads((p / 'nora219.json').read_text())['mode'] == 'nora': phases.append(dict(set='F406', take=p.parent.name, **phase(read(p))))
assert len(phases) == 27
one = [p for p in phases if p['uploads'] == 2]; two = [p for p in phases if p['uploads'] == 3]
assert len(one) + len(two) == 27
rule = dict(three=[min(p['first_x'] for p in two), max(p['first_x'] for p in two)], two=[min(p['first_x'] for p in one), max(p['first_x'] for p in one)], max_prev_x=max(p['prev_x'] for p in phases), n=[len(two), len(one)])
assert rule['three'][1] < rule['two'][0] and rule['max_prev_x'] < rule['three'][0]
pairs = []
for a, b in combinations(takes, 2):
    r = u.pair(takes[a], takes[b])['windows']
    for k, w in r.items(): pairs.append(dict(left=a, right=b, window=k, comparable=w['comparable'], blocks='; '.join(w['blocks']), notes='; '.join(w['notes']), both_zero=w['both_zero']))
write('windows.csv', table); write('conditions.csv', cond); write('phase.csv', phases); write('pairs.csv', pairs)
(HERE / 'rule.json').write_text(json.dumps(rule, indent=1) + '\n')
for c in cond: print(*c.values(), sep=' | ')
for t in table: print(t['take'], t['window'], t['prior_uploads'], t['prior_bytes'], t['prior_event_frames'], '|', t['groups'], '| ev', t['evictions'], '|', t['alloc_at_start'], t['alloc_at_end'], '| pend', t['pending_rows'], t['pending_starts'], t['pending_carried_in'], '| rows', t['rows'], t['displayed'], t['empty_bins'], t['first_offset_ms'], t['end_offset_ms'], t['max_step_ms'], '| h', t['heat'], t['battery'], '| enc', t['encode_other_median_ms'], t['encode_upload_ms'])
print(rule, 'gap', min(p['gap_ms'] for p in phases), max(p['gap_ms'] for p in phases), {(p['uploads'], p['evict_steps'], p['evicted_alloc'], p['net_alloc']) for p in phases})
ok = [c['take'] for c in cond if c['accepted']]
for k in WIN: print(k, 'comparable', [(p['left'][:2], p['right'][:2]) for p in pairs if p['window'] == k and p['comparable'] and p['left'] in ok and p['right'] in ok])
