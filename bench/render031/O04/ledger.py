"""O04 ledger parser. Standard library, light CPU.

  python3 -B ledger.py OUT RUN_DIR [RUN_DIR ...] [--preroll 60]

Each RUN_DIR holds o04_jobs.csv and o04_frames.csv from a copy patched with
O04 (O04_OUT=1 under nora.py), optionally tile04_frames.csv for a cross-check.
OUT must not exist. Writes OUT/summary.json, OUT/stages.csv, OUT/checks.csv,
OUT/jobs.csv.

Durations are taken as written by the probe (Instant differences of one
ticket). This script never subtracts logged times, never pairs rows by tile id
and never clamps. Segment of a job = segment of the frame whose advance sent it
(preroll = the first --preroll measured frames). Inline settle tickets (s<n>)
have no queue.
"""
from pathlib import Path
import argparse, csv, json, math, statistics, sys
from collections import Counter, defaultdict

STAGES = ['send_try_us', 'queue_us', 'recv_probe_us', 'gen_us', 'probe_gap_us',
          'handoff_us', 'ready_us', 'total_us', 'upload_us']
MISS = ['miss_queued', 'miss_gen', 'miss_ready', 'miss_rejected', 'miss_blocked',
        'miss_unplanned', 'miss_other']


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    return xs[max(0, min(len(xs) - 1, math.ceil(q / 100 * len(xs)) - 1))]


def stats(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return dict(n=0)
    return dict(n=len(xs), mean=round(statistics.fmean(xs), 1), p50=pct(xs, 50),
                p95=pct(xs, 95), p99=pct(xs, 99), max=max(xs))


def num(v):
    return float(v) if v not in ('', None) else None


def read(path):
    with open(path, newline='') as f:
        return list(csv.DictReader(f))


def run(rd, preroll):
    rd = Path(rd)
    jobs, frames = read(rd / 'o04_jobs.csv'), read(rd / 'o04_frames.csv')
    err_file = rd / 'o04_error.txt'
    chk = dict(run=rd.name, jobs=len(jobs), frames=len(frames),
               ledger_error=err_file.read_text().strip() if err_file.exists() else '')
    formal_adv = int(frames[preroll]['adv']) if len(frames) > preroll else None
    chk['formal_from_adv'] = formal_adv
    tickets = [j['ticket'] for j in jobs]
    dup = [t for t, n in Counter(tickets).items() if n > 1]
    chk['duplicate_tickets'] = ';'.join(dup)
    last_open = frames[-1]['open_tickets'] if frames else ''
    open_q = set()
    for tok in filter(None, last_open.split(';')):
        if tok.startswith('q'):
            open_q.add(int(tok[1:].split(':')[0]))
    chk['open_at_end'] = last_open
    q = {int(t[1:]) for t in tickets if t.startswith('q')}
    top = max(q | open_q, default=0)
    missing = sorted(set(range(1, top + 1)) - q - open_q)
    chk['missing_q_tickets'] = ';'.join(map(str, missing))
    chk['err_rows'] = sum(1 for j in jobs if j['err'])
    chk['err_kinds'] = ';'.join(f'{k}:{n}' for k, n in sorted(Counter(
        e for j in jobs for e in j['err'].split(';') if e).items()))
    neg = sum(1 for j in jobs for s in STAGES if j[s] and float(j[s]) < 0)
    chk['negative_fields'] = neg
    for j in jobs:
        a = int(j['send_adv']) if j['send_adv'] else None
        j['segment'] = 'unknown' if a is None or formal_adv is None else ('formal' if a >= formal_adv else 'preroll')
        j['run'] = rd.name
    # frame consistency
    bad_sum = [f['frame_seq'] for f in frames if sum(int(f[m]) for m in MISS) != int(f['miss'])]
    chk['frames_split_mismatch'] = len(bad_sum)
    chk['frames_with_other'] = sum(1 for f in frames if int(f['miss_other']))
    chk['other_tile_frames'] = sum(int(f['miss_other']) for f in frames)
    t4 = rd / 'tile04_frames.csv'
    if t4.exists():
        tf = {r['frame_seq']: r for r in read(t4)}
        diff = [f['frame_seq'] for f in frames
                if f['frame_seq'] in tf and (tf[f['frame_seq']]['miss_ids'] != f['miss_ids']
                                             or int(tf[f['frame_seq']]['need']) != int(f['need']))]
        chk['tile04_frames'] = len(tf)
        chk['tile04_miss_or_need_differs'] = len(diff)
        # Old TILE04 split, on frames without O04 'other':
        #   inflight = queued + gen + ready,  queued = rejected + blocked.
        dq = [f['frame_seq'] for f in frames if f['frame_seq'] in tf and not int(f['miss_other']) and (
            int(tf[f['frame_seq']]['miss_queued']) != int(f['miss_rejected']) + int(f['miss_blocked'])
            or int(tf[f['frame_seq']]['miss_inflight'])
            != int(f['miss_queued']) + int(f['miss_gen']) + int(f['miss_ready']))]
        chk['tile04_split_differs'] = len(dq)
    else:
        chk['tile04_frames'] = 0
    # retries: same tile ticketed again after a refusal
    by_id = defaultdict(list)
    for j in sorted(jobs, key=lambda j: (j['kind'], int(j['ticket'][1:]))):
        by_id[j['id']].append(j)
    retry = Counter()
    for seq in by_id.values():
        for a, b in zip(seq, seq[1:]):
            retry[(a['outcome'], b['outcome'])] += 1
    chk['stale'] = sum(1 for j in jobs if j['outcome'] == 'stale')
    chk['kept_reentered'] = sum(1 for j in jobs if j['outcome'] != 'stale' and j['reentered'] == '1')
    return chk, jobs, frames, retry


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('out')
    ap.add_argument('runs', nargs='+')
    ap.add_argument('--preroll', type=int, default=60)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=False)
    checks, alljobs, summary = [], [], {}
    stage_rows = []
    for rd in a.runs:
        chk, jobs, frames, retry = run(rd, a.preroll)
        checks.append(chk)
        alljobs += jobs
        per = {}
        for seg in ('preroll', 'formal'):
            js = [j for j in jobs if j['segment'] == seg]
            per[seg] = dict(outcomes=dict(Counter(j['outcome'] for j in js)),
                            kinds=dict(Counter(j['kind'] for j in js)))
            for kind in ('q', 's'):
                for outcome in sorted({j['outcome'] for j in js if j['kind'] == kind}) + ['*']:
                    sel = [j for j in js if j['kind'] == kind and (outcome == '*' or j['outcome'] == outcome)]
                    if not sel:
                        continue
                    for s in STAGES:
                        st = stats([num(j[s]) for j in sel])
                        if st['n']:
                            stage_rows.append(dict(run=chk['run'], segment=seg, kind=kind, outcome=outcome,
                                                   stage=s, **st))
            fs = frames[a.preroll:] if seg == 'formal' else frames[:a.preroll]
            per[seg]['frames'] = len(fs)
            per[seg]['miss_tile_frames'] = sum(int(f['miss']) for f in fs)
            for m in MISS:
                per[seg][m] = sum(int(f[m]) for f in fs)
            per[seg]['render_probe_us'] = round(sum(float(f['render_prev_us']) + float(f['self_us']) for f in fs), 1)
            per[seg]['worker_probe_us'] = round(sum(float(f['worker_prev_us']) for f in fs), 1)
        per['retry_pairs'] = {f'{x}->{y}': n for (x, y), n in sorted(retry.items())}
        summary[chk['run']] = per
    with open(out / 'summary.json', 'x') as f:
        json.dump(dict(preroll=a.preroll, runs=summary, checks=checks), f, indent=1, ensure_ascii=False)
    for name, rows in (('checks.csv', checks), ('stages.csv', stage_rows), ('jobs.csv', alljobs)):
        if not rows:
            continue
        keys = list(dict.fromkeys(k for r in rows for k in r))
        with open(out / name, 'x', newline='') as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
    bad = [c['run'] for c in checks if c['ledger_error'] or c['duplicate_tickets'] or c['missing_q_tickets']
           or c['negative_fields'] or c['err_rows'] or c['frames_split_mismatch'] or c['other_tile_frames']
           or c.get('tile04_miss_or_need_differs')]
    print(json.dumps(dict(runs=len(checks), flagged=bad), ensure_ascii=False))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
