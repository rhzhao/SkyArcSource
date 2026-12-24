"""Presentation, command overlap and matched-block statistics in 10 ns ticks."""
from statistics import median

SEC, MS = 100000000, 100000
GROUPS = [(1, 'clear', 'ABBA'), (0, 'clear', 'ABBA'), (1, 'clear', 'BAAB'),
          (1, 'direct', 'ABBA'), (0, 'clear', 'BAAB')]
RANGES = {'formal': (0, 12), 'shock': (7.8, 9.1), 'core': (7.5, 8.5),
          'early': (7.8, 8.0), 'middle': (8.0, 8.3), 'late': (8.3, 9.1)}


def check(ok, why):
    if not ok:
        raise ValueError(why)


def pct(values, n):
    return sorted(values)[(n*len(values)-1)//100] if values else None


def worst(rows):
    # Same (p,p+1] event count as duo-results.py. First tie wins.
    candidates = []
    j = 0
    for i, r in enumerate(rows):
        end = r['p']+SEC
        if end > rows[-1]['p']:
            break
        while j < len(rows) and rows[j]['p'] <= end:
            j += 1
        candidates.append((j-i-1, i, j))
    count, i, j = min(candidates)
    return count, i, j, sum(n == count for n, _, _ in candidates)


def coverage(spans):
    """Return interval union and duration at depth >= 2, even with triple overlap."""
    depth = prev = double = 0
    merged = []
    for point, change in sorted((x, d) for a, b in spans for x, d in ((a, 1), (b, -1))):
        if depth >= 2:
            double += point-prev
        if depth == 0:
            start = point
        depth += change
        if depth == 0:
            merged.append((start, point))
        prev = point
    return merged, double


def intersection(left, right):
    i = j = total = 0
    while i < len(left) and j < len(right):
        a, b = left[i]
        c, d = right[j]
        total += max(0, min(b, d)-max(a, c))
        if b < d:
            i += 1
        else:
            j += 1
    return total


def pipeline(rows, phase):
    spans = [(r['a'], r['b']) for r in rows]
    gpu, multi = coverage(spans)
    union = sum(b-a for a, b in gpu)
    wall = spans[-1][1]-spans[0][0]
    adjacent = [max(0, b-c)/MS for (_, b), (c, _) in zip(spans, spans[1:])]
    out = dict(gpu_union_ms=union/MS, gpu_span_ms=wall/MS, gpu_gap_ms=(wall-union)/MS,
               gpu_ge2_ms=multi/MS, gpu_ge2_pct=100*multi/wall,
               gpu_sum_ms=sum(b-a for a, b in spans)/MS,
               gpu_adj_overlap_n=sum(x > 0 for x in adjacent),
               gpu_adj_overlap_p50_ms=pct(adjacent, 50), gpu_adj_overlap_p95_ms=pct(adjacent, 95))
    # CPU t is relative. The latest feasible epoch assumes at least one
    # instantaneous observe→GPU start. These scenarios do not identify it.
    epoch = min(r['a'] - r['u'] - round(r['cpu_ms']*MS) for r in phase)
    all_gpu, _ = coverage([(r['a'], r['b']) for r in phase])
    cpu, _ = coverage([(r['u'], r['u']+round(r['cpu_ms']*MS)) for r in rows])
    duration = sum(b-a for a, b in cpu)
    out['cpu_epoch_proxy_s'] = epoch/SEC
    for delay in (0, 5, 15):
        shift = epoch - delay*MS
        shared = intersection([(a+shift, b+shift) for a, b in cpu], all_gpu)
        out[f'cpu_gpu_model_{delay}ms_pct'] = 100*shared/duration
    return out


def measure(rows, label, phase, anchor=None):
    # No gap across phase or fixed-window boundaries. Worst 1s alone
    # explicitly includes the open-left anchor for its first interval.
    check(len(rows) >= 1, 'empty window '+label)
    preceding = ([anchor] if anchor else []) + rows
    pairs = [((y['p']-x['p'])/MS, y['streaming']) for x, y in zip(preceding, preceding[1:])
             if x['p'] > 0 and y['p'] > 0]
    dt = [g for g, _ in pairs]
    check(dt, 'no adjacent presentation interval in '+label)
    heat = [r['thermal'] for r in rows]
    n = len(rows)
    missing = sum(r['p'] <= 0 for r in rows)
    out = dict(window=label, frames=n, present_n=n-missing, missing=missing,
               gaps=len(dt), first_t=rows[0]['t'], last_t=rows[-1]['t'],
               seconds=sum(dt)/1000, fps=1000*len(dt)/sum(dt) if anchor is None else n,
               p50_ms=pct(dt, 50), p95_ms=pct(dt, 95), p99_ms=pct(dt, 99),
               longest_ms=max(dt), over33_5_pct=100*sum(d > 33.5 for d in dt)/len(dt),
               streaming_n=sum(r['streaming'] for r in rows),
               thermal_min=min(heat), thermal_max=max(heat),
               thermal_path='/'.join(str(v) for i, v in enumerate(heat) if not i or heat[i-1]!=v),
               skips=sum(r['skips'] for r in rows), peak_mib=max(r['allocated_bytes'] for r in rows)/2**20)
    out['streaming_pct'] = 100*out['streaming_n']/n
    for s in (0, 1):
        gaps = [g for g, flag in pairs if flag == s]
        out[f'stream{s}_gaps'] = len(gaps)
        out[f'stream{s}_p95_ms'] = pct(gaps, 95)
    for k in ('cpu', 'drawable', 'encode', 'hud'):
        vals = [r[k+'_ms'] for r in rows if k != 'hud' or r['hud_ms'] > 0]
        out[k+'_med_ms'] = median(vals) if vals else None
        out[k+'_p95_ms'] = pct(vals, 95)
    gpu = [(r['b']-r['a'])/MS for r in rows]
    out.update(gpu_med_ms=median(gpu), gpu_p95_ms=pct(gpu, 95),
               lag_p95_ms=pct([(r['p']-r['b'])/MS for r in rows if r['p'] > 0], 95),
               **pipeline(rows, phase))
    return out


def reduce_run(rows):
    warm = [r for r in rows if r['t'] < 0]
    timed = rows[len(warm):]
    out = {'preroll': measure(warm, 'preroll', warm)}
    for label, (lo, hi) in RANGES.items():
        subset = [r for r in timed if lo <= r['t'] < hi]
        if len(subset) < 2 and label in ('early', 'middle', 'late'):
            continue
        out[label] = measure(subset, label, timed)
        out[label]['frames_per_route_s'] = len(subset)/(hi-lo)
    low, i, j, ties = worst(timed)
    at = timed[i]
    out['formal'].update(worst_1s=low, worst_anchor_t=at['t'], worst_anchor_present_s=at['present_s'],
                         worst_from_first_present_s=(at['p']-timed[0]['p'])/SEC, worst_ties=ties)
    if low:
        out['worst_1s'] = measure(timed[i+1:j], 'worst_1s', timed, anchor=at)
    return out


METRICS = ('fps worst_1s p95_ms p99_ms longest_ms over33_5_pct streaming_pct cpu_med_ms cpu_p95_ms '
           'encode_p95_ms drawable_p95_ms gpu_med_ms gpu_p95_ms gpu_ge2_pct gpu_adj_overlap_p50_ms '
           'cpu_gpu_model_0ms_pct lag_p95_ms peak_mib skips').split()


def contrast(values, order):
    # Both directions are diagnostic minus normal, regardless of chronology.
    arms = {s: [v for v, k in zip(values, order) if k == s] for s in 'AB'}
    a, b = arms['A'], arms['B']
    fwd, rev = (b[0]-a[0], b[1]-a[1]) if order == 'ABBA' else (b[1]-a[1], b[0]-a[0])
    da, db = a[1]-a[0], b[1]-b[0]
    return dict(s0=values[0], s1=values[1], s2=values[2], s3=values[3],
                normal_avg=sum(a)/2, diag_avg=sum(b)/2, forward_B_A=fwd, reverse_B_A=rev,
                mean_B_A=(fwd+rev)/2, normal_drift=da, diag_drift=db,
                drift_envelope=max(abs(da), abs(db)), same_sign=int(fwd*rev > 0))


def blocks(sequence_runs):
    groups, comparisons = [], []
    for g, (period, diag, order) in enumerate(GROUPS):
        batch = sequence_runs[g*4:g*4+4]
        heat = sorted({run['formal']['thermal_path'] for run in batch})
        state = 'partial' if batch else 'pending'
        if len(batch) == 4:
            state = 'descriptive' if len(heat) == 1 and '/' not in heat[0] else 'mixed_heat'
        info = dict(group=g+1, id=14*(period+1), diagnostic=diag, order=order,
                    slots=f'{g*4}-{g*4+3}', completed=len(batch), state=state, heat='|'.join(heat))
        groups.append(info)
        if len(batch) < 4:
            continue
        for label in ('formal', 'shock', 'core', 'worst_1s', 'early', 'middle', 'late'):
            if not all(label in run for run in batch):
                continue
            for k in METRICS:
                if k == 'worst_1s' and label != 'formal':
                    continue
                vals = [run[label][k] for run in batch]
                if None not in vals:
                    comparisons.append(dict(**info, window=label, metric=k, **contrast(vals, order)))
    return groups, comparisons
