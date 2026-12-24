#!/usr/bin/env python3
"""Compare A jump, B preloaded jump and C fly-in on the same replay.

python3 -B window.py --cycles entry-191.csv -o NEW_REPORT RUN_A RUN_B RUN_C ...
Each directory contains data/flight.csv. data/entrance.csv, when available,
checks the counts and supplies the original jump and first calm timestamps.
Only screen_* includes queued P/W/R presentations. Other windows select their source phase. The first
F frame and the wall-clock cost of W/R are also reported independently. Timings use integer ticks of the recorder's media
clock. Windows are half-open from request_s. Advance controls work attribution,
present controls visible gaps, and events.csv links the two. Crossings never
become within-bin intervals. First wait is separate from frame intervals.

worst_1s counts new frames in (t,t+1s] at the window start and at each visible
frame with one full second observed. present_worst_1s uses only frame starts.
FPS uses the mean present interval. origin_fps counts presentations since
the window start, including initial wait. Short windows have no rate or
complete second. The legacy 'steady' label means post-1s, NOT fully streamed. 'settled' is separate. steady_clean also drops work begun
before 1s and starts the rate clock with the first retained presentation.
route_zero and route_steady use the replay zero, which can precede the first
F submission. Missing callbacks (-1) invalidate scoring. Explicitly unshown
frames (0) are counted and their stall remains visible in adjacent gaps.
settled starts at the confirmed calm streak's beginning, not its later latch.
Build time is charged on receipt and may overlap CPU work. gpu_ms measures
a command buffer, not individual stages. The stream uses in-memory meshes.
Pairs use the same arm, build, shot, thermal level and parked pose. Common
windows use overlapping replay locations rather than a shared wall clock.
Positive gain is better. This comparison alone cannot establish shader gains.
"""
import argparse
from bisect import bisect_left, bisect_right
from collections import defaultdict
import csv
import hashlib
import io
from itertools import groupby
import json
import math
from pathlib import Path
from statistics import median

SEC = 100_000_000
MS = SEC // 1000
BINS = [(0, '0-200ms'), (SEC//5, '200-500ms'), (SEC//2, '500-1000ms'), (SEC, 'steady')]
DURATION = (9, 8, 6, 5, 8, 5, 7, 5, 5, 5, 5, 5, 5, 12)
TIMES = 'request_s zero_s advance_s commit_s gpu_start_s gpu_end_s present_s'.split()
COUNTS = 'uploads upload_bytes build_us upload_us evictions'.split()
NUMBERS = 'x y z speed cpu_ms drawable_ms encode_ms hud_ms'.split()
REQUIRED = ('id entry enter_phase variant period entry_seq t enter_t status pending ready streaming skips '
            'allocated_bytes thermal interrupted low_power quality rt fx w h out_w out_h mist_test full_mirror todo').split()
FIXED = dict(status='4', interrupted='0', low_power='0', quality='1', rt='1', fx='1', w='1536', h='1081',
             out_w='2853', out_h='2007', mist_test='0', full_mirror='0')
SCORES = ('fps origin_fps worst_1s p95_ms p99_ms max_gap_ms gt50 gt100 unpresented pending_frames todo_peak '
          'upload_bytes build_us upload_us gpu_p95_ms drawable_p95_ms latency_p95_ms').split()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def ticks(n):
    return round(float(n) * SEC)


def number(n):
    n = float(n)
    check(math.isfinite(n), 'nonfinite number')
    return n


def csv_rows(raw):
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    check(reader.fieldnames and len(set(reader.fieldnames)) == len(reader.fieldnames), 'invalid header')
    rows = list(reader)
    check(rows and all(None not in r and None not in r.values() for r in rows), 'empty or ragged CSV')
    return rows


def convert(row):
    r = dict(row)
    for name in TIMES:
        r[name] = ticks(r[name])
    for name in COUNTS + ['todo', 'allocated_bytes', 'skips', 'pending', 'streaming', 'ready']:
        r[name] = int(r[name])
        check(r[name] >= 0, f'negative {name}')
    for name in NUMBERS:
        r[name] = number(r[name])
    r['route'] = ticks(r['enter_t']) if r['enter_t'] else None
    return r


def percentile(values, q):
    if values:
        return sorted(values)[math.ceil(q * len(values) / 100) - 1]


def clock_stats(times, origin):
    """Compute moments only inside this particular sequence and clock window."""
    check(all(b > a for a, b in zip(times, times[1:])), 'nonmonotonic shown timestamps')
    gaps = [(b-a)/MS for a, b in zip(times, times[1:])]
    elapsed = times[-1]-times[0] if times else 0
    result = dict(shown=len(times), gaps=len(gaps), span_ms=elapsed/MS, first_wait_ms=None,
                  mean_gap_ms=elapsed/MS/len(gaps) if gaps else None,
                  p95_ms=percentile(gaps, 95), p99_ms=percentile(gaps, 99),
                  max_gap_ms=max(gaps, default=None), gt50=sum(g > 50 for g in gaps),
                  gt100=sum(g > 100 for g in gaps), fps=None, origin_fps=None, present_worst_1s=None,
                  worst_1s=None, worst_start_ms=None)
    if not times:
        return result
    result['first_wait_ms'] = (times[0]-origin)/MS
    if elapsed >= SEC:
        result['fps'] = len(gaps)*SEC/elapsed
    starts = [(bisect_right(times, t+SEC)-i-1, t) for i,t in enumerate(times) if t+SEC <= times[-1]]
    if starts:
        result['present_worst_1s'] = min(starts)[0]
    if origin+SEC <= times[-1]:
        result['origin_fps'] = (len(times)-bisect_right(times,origin))*SEC/(times[-1]-origin)
        starts.append((bisect_right(times, origin+SEC)-bisect_right(times, origin), origin))
        result['worst_1s'], start = min(starts)
        result['worst_start_ms'] = (start-origin)/MS
    return result


def heat(frames):
    return '/'.join(sorted({r['thermal'] for r in frames}))


def pending(r):
    return bool(r['pending'] or r['todo'])


def stats(work, shown, start, work_start=None):
    cutoff = start if work_start is None else work_start
    values = clock_stats([r['present_s'] for r in shown], start)
    values.update(frames=len(work), heat=heat(work), unpresented=sum(r['present_s'] <= 0 for r in work),
                  no_callback=sum(r['present_s'] < 0 for r in work), skips=sum(r['skips'] for r in work),
                  pending_frames=sum(map(pending, work)), stream_frames=sum(r['streaming'] for r in work),
                  todo_peak=max((r['todo'] for r in work), default=None), todo_end=work[-1]['todo'] if work else None,
                  peak_mib=max((r['allocated_bytes']/2**20 for r in work), default=None),
                  upload_peak_bytes=max((r['upload_bytes'] for r in work), default=None),
                  latency_p95_ms=percentile([(r['present_s']-r['advance_s'])/MS for r in shown], 95),
                  late_from_before=sum(r['advance_s'] < cutoff for r in shown))
    for col in COUNTS:
        values[col] = sum(r[col] for r in work)
    # See stream.py. The in-memory mesh path has no per-frame disk reads.
    values['stream_disk_bytes'] = 0
    for key in ('drawable', 'cpu', 'encode', 'hud', 'gpu'):
        v = [r[key+'_ms'] for r in work]
        values[key+'_p95_ms'] = percentile(v, 95)
        values[key+'_max_ms'] = max(v, default=None)
    return values


def bin_name(offset):
    return next((name for start, name in reversed(BINS) if offset >= start), 'before')


def events(rows, ident, request, settle, tables):
    last = None
    edges = [(request+t, name) for t,name in BINS]
    if settle is not None:
        edges.append((settle, 'settled'))
    for r in rows:
        a, c, gs, ge, p = (r[k] for k in TIMES[2:])
        phase = r['enter_phase']
        shown = p > 0
        work_bin = bin_name(a-request)
        exposure = bin_name(p-request) if shown else 'unpresented'
        gap, crossed = None, []
        if shown and last:
            gap = (p-last['present_s'])/MS
            crossed = [name for edge,name in edges if last['present_s'] < edge <= p]
            if phase != last['enter_phase']:
                crossed.insert(0, last['enter_phase']+'->'+phase)
            if crossed:
                tables['crossings'].append(dict(ident, previous_line=last['line'], line=r['line'],
                    from_ms=(last['present_s']-request)/MS, to_ms=(p-request)/MS, gap_ms=gap,
                    boundaries=' '.join(crossed)))
        r['gpu_ms'] = (ge-gs)/MS
        item = dict(ident, line=r['line'], phase=phase, enter_t=r['enter_t'], heat=r['thermal'],
                    work_bin=work_bin, visible_bin=exposure, advance_ms=(a-request)/MS, commit_ms=(c-request)/MS,
                    present_ms=(p-request)/MS if shown else None, present_stamp=r['present_s']/SEC,
                    advance_to_glass_ms=(p-a)/MS if shown else None,
                    commit_to_glass_ms=(p-c)/MS if shown else None,
                    gpu_wait_ms=(gs-c)/MS, gpu_ms=r['gpu_ms'], gpu_to_glass_ms=(p-ge)/MS if shown else None,
                    gap_ms=gap, crossed=' '.join(crossed))
        for key in COUNTS + ['todo','streaming','pending','ready','skips','status','drawable_ms','cpu_ms','encode_ms','hud_ms']:
            item[key] = r[key]
        tables['events'].append(item)
        if shown:
            last = r


def ready_time(rows, side, col):
    """ready is latched. Only the sidecar knows the exact calm start."""
    exact = ticks(side[col]) if side else -1
    latch = next((j for j,r in enumerate(rows) if r['ready']), None)
    if latch is None:
        return (exact if exact > 0 else None), None
    j = latch
    while j and not rows[j-1]['pending']:
        j -= 1
    return (exact if exact > 0 else rows[j]['commit_s']), rows[latch]['commit_s']


def analyze(raw, batch, build, side, tables, prior_errors=()):
    rows = [convert(r) for r in raw]
    r = rows[0]
    i, kind, seq, arm = r['id'], r['entry'], int(r['entry_seq']), r['variant']
    check(kind in ('A', 'B', 'C') and 1 <= int(i) <= 56, 'invalid entry or shot')
    period, leg = divmod(int(i)-1, 14)
    ident = dict(batch=batch, build=build, seq=seq, id=i, period=period, entry=kind, arm=arm)
    phases = {k: [q for q in rows if q['enter_phase'] == k] for k in 'PWRF'}
    park, pre, roll, flight = (phases[k] for k in 'PWRF')
    req, zero = r['request_s'], r['zero_s']
    check(flight and req > 0 and zero > 0, 'missing F or request/zero clock')
    shown = [q for q in flight if q['present_s'] > 0]
    reasons = list(prior_errors)
    def flag(bad, code):
        if bad and code not in reasons:
            reasons.append(code)
    actual = ''.join(k for k,_ in groupby(rows, lambda q:q['enter_phase']))
    flag(actual != {'A':'PF', 'B':'PWF', 'C':'PRF'}[kind], 'phase_order')
    flag(arm == 'D' and period > 1, 'D_outside_day_dusk')
    flag(any(q.get('block',arm) != arm for q in rows), 'arm_block')
    flag(heat(rows) not in ('0','1','2'), 'heat')
    flag(any(a['advance_s'] >= b['advance_s'] for a,b in zip(rows, rows[1:])), 'advance_order')
    flag(any(q['present_s'] < 0 for q in flight), 'missing_callback')
    flag(any(q['present_s'] < 0 for q in pre+roll), 'missing_prep_callback')
    flag(any(q['present_s'] < req for q in shown), 'pre_request_F')
    flag(req < zero or (kind != 'C' and zero != req), 'request_zero')
    flag(any(q['present_s'] > 0 and q['present_s'] < q['advance_s'] for q in rows), 'presentation_clock')
    for q in rows:
        flag(any(q[k] != r[k] for k in ('id','entry','variant','request_s','zero_s')) or
             int(q['period']) != period or int(q.get('step', seq)) != seq, 'identity')
        for k,v in FIXED.items():
            flag(q[k] != v, k)
        flag(q['pending'] != q['streaming'] or q['pending'] > 1 or q['ready'] > 1, 'stream_flags')
        flag(not (0 < q['gpu_start_s'] < q['gpu_end_s']) or q['commit_s'] < q['advance_s'], 'invalid_clock')
        t, ph = q['route'], q['enter_phase']
        if ph == 'P':
            flag(t is not None, 'park_pose')
            continue
        check(t is not None, 'missing route time')
        flag(t != ticks(q['t']) or (ph=='W' and t!=0) or (ph=='R' and t>=0) or
             (ph=='F' and not 0 <= t <= DURATION[leg]*SEC), 'replay_time')
    flag(any(a['route'] >= b['route'] for a,b in zip(flight,flight[1:])), 'route_order')
    flag(abs((flight[0]['advance_s']-zero)-flight[0]['route']) > 2*MS, 'zero_clock')
    first = next((q['present_s'] for q in shown if q['present_s'] >= req), None)
    flag(first is None, 'no_F_presentations')
    jump = ticks(side['jump_s']) if side else (pre or roll or flight)[0]['advance_s']
    warm, warm_latch = ready_time(pre, side, 'ready_s')
    settle, latch = ready_time(flight, side, 'settle_s')
    flag(kind == 'B' and (warm_latch is None or (side and side['prep_timeout'] != '0')), 'prep_timeout')
    flag(settle is not None and not (req <= settle <= flight[-1]['commit_s']), 'settle_clock')
    if side:
        flag((side['id'],side['entry']) != (i,kind) or ticks(side['zero_s']) != zero or
             ticks(side['request_s']) != req or ticks(side['first_present_s']) != (first or -SEC) or
             abs(ticks(side['first_wait_s']) - (first-req if first else -SEC)) > 101, 'entrance_clock')
        flag(not 0 < jump <= zero or (kind == 'A' and jump != req), 'jump_clock')
        flag(int(side['frames']) != len(flight) or int(side['unpresented']) != len(flight)-len(shown), 'entrance_counts')
        flag(ticks(side['end_s']) <= 0 or ticks(side['end_s'])-zero < DURATION[leg]*SEC-2*MS, 'incomplete')
        flag((ticks(side['settle_s']) > 0) != (latch is not None), 'settle_flag')
    events(rows, ident, req, settle, tables)
    windows = {}
    display = [q for q in rows if q['present_s'] > 0]
    def window(name, start, end=math.inf, clean=False, phase='F'):
        # Present-time continuity includes old submissions. Never use those
        # as newly rendered frames of the incoming world.
        def use(r):
            return phase is None or r['enter_phase'] == phase
        work = [q for q in rows if use(q) and start <= q['advance_s'] < end]
        visible = [q for q in display if use(q) and start <= q['present_s'] < end and (not clean or q['advance_s'] >= start)]
        origin = visible[0]['present_s'] if clean and visible else start
        values = stats(work, visible, origin, start)
        values['score_offset_ms'] = (origin-start)/MS
        values['queued_non_F'] = sum(q['enter_phase'] != 'F' for q in visible)
        values['shown_later'] = sum(q['present_s'] >= end for q in work)
        windows[name] = values
        tables['windows'].append(dict(ident, window=name, start_ms=(start-req)/MS,
            end_ms=(end-req)/MS if math.isfinite(end) else None, **values))
    window('screen_full', req, phase=None)
    window('screen_route_zero', zero, phase=None)
    window('full', req)
    window('route_zero', zero)
    window('route_steady', zero+SEC)
    for ix,(t, label) in enumerate(BINS):
        end = req+BINS[ix+1][0] if ix+1 < len(BINS) else math.inf
        window(label, req+t, end)
        window('screen_'+label, req+t, end, phase=None)
    window('steady_clean', req+SEC, clean=True)
    if settle is not None:
        window('settled', settle)
    if latch is not None:
        window('confirmed', latch)
    if pre or roll:
        window('preload' if pre else 'preroll', jump, req, phase='W' if pre else 'R')
        window('screen_prep', jump, req, phase=None)
    full, steady = windows['full'], windows['steady']
    if side:
        # The recorder's sidecar only counts the F submissions.
        gaps = clock_stats([q['present_s'] for q in shown],req)
        flag(abs(number(side['max_gap_s'])*1000-(gaps['max_gap_ms'] or 0)) > .0011, 'entrance_gap')
    flag(steady['present_worst_1s'] is None, 'short_steady')
    delay = lambda t: (t-req)/MS if t is not None else None
    last_park = max((q['present_s'] for q in park if q['present_s'] > 0), default=None)
    first_target = next((q['present_s'] for q in pre+roll+flight if q['present_s'] > 0), None)
    entry = dict(ident, heat=heat(rows), heat_F=heat(flight), phases=actual, sidecar=int(bool(side)),
                 park_ms=(jump-park[0]['advance_s'])/MS if park else None, prep_ms=(req-jump)/MS,
                 next_display_ms=windows['screen_full']['first_wait_ms'], prep_unpresented=sum(q['present_s']<=0 for q in pre+roll),
                 prep_missed_callbacks=sum(q['present_s']<0 for q in pre+roll),
                 prep_peak_cpu_ms=max((q['cpu_ms'] for q in pre+roll),default=0),
                 prep_peak_submit_ms=max(((q['commit_s']-q['advance_s'])/MS for q in pre+roll),default=0),
                 prep_first_target_ms=(first_target-jump)/MS if first_target else None,
                 park_target_gap_ms=(first_target-last_park)/MS if first_target and last_park else None,
                 park_todo=park[-1]['todo'] if park else None,
                 request_s=req/SEC, zero_s=zero/SEC, request_minus_zero_ms=(req-zero)/MS,
                 first_wait_ms=delay(first), jump_wait_ms=(first-jump)/MS if first else None,
                 preload_ready_ms=delay(warm), pre_confirmed_ms=delay(warm_latch),
                 settle_ms=delay(settle), ready_latch_ms=delay(latch),
                 last_pending_ms=delay(max((q['advance_s'] for q in flight if pending(q)), default=None)),
                 last_pending_shown_ms=delay(max((q['present_s'] for q in shown if pending(q)), default=None)),
                 late_pending=sum(pending(q) and q['advance_s'] < req+SEC <= q['present_s'] for q in flight),
                 stream_todo_mismatch=sum(bool(q['pending']) != bool(q['todo']) for q in flight),
                 pending_after_ready=sum(latch is not None and q['advance_s'] >= latch and pending(q) for q in flight),
                 pending_after_1s=steady['pending_frames'], todo_last=full['todo_end'],
                 old_after_request=sum(q['enter_phase']!='F' and q['present_s']>=req for q in rows),
                 late_after_1s=steady['late_from_before'],
                 delayed_uploads=sum(q['uploads'] for q in flight if q['advance_s'] < req+SEC <= q['present_s']),
                 frames=len(flight), unpresented=full['unpresented'], no_callback=full['no_callback'],
                 usable=int(not reasons), reason=' '.join(reasons))
    prep = windows.get('preload', windows.get('preroll', {}))
    for metric in ('upload_bytes','build_us','upload_us','frames','shown','max_gap_ms','skips','shown_later'):
        entry['prep_'+metric] = prep.get(metric, 0) if metric != 'max_gap_ms' else prep.get(metric)
    # Gaps between warmup presentations alone exclude any initial synchronous
    # freeze. Preserve both that statistic and the actual boundary-crossing gap.
    entry['prep_interior_gap_ms'] = entry['prep_max_gap_ms']
    entry['prep_max_gap_ms'] = max((v for v in (entry['prep_interior_gap_ms'],entry['park_target_gap_ms'])
                                    if v is not None), default=None) if pre or roll else None
    for label in ('screen_full','full','steady','steady_clean','route_zero','route_steady'):
        for k in ('fps','origin_fps','worst_1s','p95_ms','p99_ms','gt50','gt100'):
            entry[label+'_'+k] = windows[label][k]
    tables['entries'].append(entry)
    if reasons:
        tables['failures'].append(dict(ident, reason=entry['reason']))
    return entry, flight, windows, tuple(park[0][k] for k in ('x','y','z')) if park else ()


def common_route(a, b):
    """Check nearby replay poses with one 120 Hz physics tick of rounding slack."""
    lo = max(a[0]['route'], b[0]['route'])
    hi = min(a[-1]['route'], b[-1]['route'])
    bt = [r['route'] for r in b]
    offsets, matched, excess = [], [], []
    for row in a:
        t = row['route']
        if not lo <= t <= hi:
            continue
        j = bisect_left(bt,t)
        other = min(b[max(0,j-1):j+1], key=lambda x: abs(x['route']-t))
        dt = abs(other['route']-t)/SEC
        if dt > 1/30:
            continue
        distance = math.sqrt(sum((row[k]-other[k])**2 for k in ('x','y','z')))
        excess.append(distance - max(row['speed'], other['speed'])*(dt+1/120))
        offsets.append(dt*1000)
        matched.append(t)
    ok = len(matched) > 1 and matched[-1]-matched[0] >= SEC and max(excess) <= .2
    return dict(overlap_start_s=lo/SEC, overlap_end_s=hi/SEC, matched=len(matched),
                max_dt_ms=max(offsets,default=None), excess_m=max(0.,max(excess)) if excess else None, pose_ok=int(ok)), lo, hi


def pair_records(base, other, tables):
    a, fa, wa, _ = base
    b, fb, wb, _ = other
    match, low, high = common_route(fa, fb)
    key = dict(build=a['build'], id=a['id'], arm=a['arm'], heat=a['heat'], entry=b['entry'],
               A_batch=a['batch'], A_seq=a['seq'], X_batch=b['batch'], X_seq=b['seq'], **match)
    if not match['pose_ok']:
        tables['failures'].append(dict(key, reason='route_mismatch_or_insufficient_overlap'))
    for label in ('screen_full','full','steady','steady_clean','route_zero','route_steady','settled','common','common_steady'):
        start = None
        if label.startswith('common') or label == 'settled':
            start = max(low, SEC if label == 'common_steady' else 0)
            if label == 'settled':
                # Individual readiness windows remain in windows.csv. For the
                # pair, require a shared, uninterrupted, post-upload suffix.
                # A later pending job cancels a previous readiness indication.
                def tail(frames):
                    last = max((i for i,q in enumerate(frames)
                                if pending(q) or q['uploads'] or q['upload_bytes']
                                or q['upload_us'] or q['evictions'] or not q['ready']), default=-1)
                    return frames[last+1]['route'] if last+1 < len(frames) else high+1
                start = max(start, tail(fa), tail(fb))
            def aligned(frames):
                f = [q for q in frames if start <= q['route'] <= high]
                shown = [q for q in f if q['present_s'] > 0]
                return stats(f, shown, shown[0]['present_s'], f[0]['advance_s']) if shown else None
            v, w = aligned(fa), aligned(fb)
        else:
            v, w = wa.get(label), wb.get(label)
        row = dict(key, window=label, aligned_start_s=start/SEC if start is not None and start<=high else None,
                   aligned_end_s=high/SEC if start is not None and start<=high else None)
        reason = []
        if not match['pose_ok']:
            reason.append('pose')
        if start is not None and high-start < SEC:
            reason.append('short_route_overlap')
        if not v or not w:
            reason.append('missing_window')
        elif v['present_worst_1s'] is None or w['present_worst_1s'] is None:
            reason.append('short_window')
        if v and w:
            extra = ('first_wait_ms jump_wait_ms prep_ms prep_unpresented prep_peak_submit_ms '
                     'prep_peak_cpu_ms park_target_gap_ms prep_upload_bytes prep_build_us prep_upload_us prep_skips park_todo').split() if label == 'full' else []
            for metric in SCORES + extra:
                x,y = (a.get(metric),b.get(metric)) if metric in extra else (v[metric],w[metric])
                row['A_'+metric], row['X_'+metric] = x,y
                if x is not None and y is not None:
                    row['gain_'+metric] = y-x if metric in ('fps','origin_fps','worst_1s') else x-y
        row.update(usable=int(not reason), reason=' '.join(reason))
        tables['pairs'].append(row)


def compare(records, tables):
    groups = defaultdict(lambda: defaultdict(list))
    for record in records:
        item, _, _, far = record
        if item['usable']:
            key = (item['build'],item['id'],item['arm'],item['heat'],far,
                   item.get('cycle'), item['seq'])
            groups[key][item['entry']].append(record)
    present = {r[0]['entry'] for r in records}
    for group in groups.values():
        # With no explicit cycle, only a unique triplet is identifiable.
        if any(len(values)>1 for values in group.values()):
            for values in group.values():
                for record in values:
                    item = record[0]
                    tables['failures'].append(dict(batch=item['batch'],seq=item['seq'],id=item['id'],
                                                   reason='ambiguous_cycle'))
            continue
        for kind in ('B','C'):
            if kind not in present or 'A' not in present:
                continue
            if group['A'] and group[kind]:
                pair_records(group['A'][0], group[kind][0], tables)
            elif group['A'] or group[kind]:
                item = (group['A'] or group[kind])[0][0]
                tables['failures'].append(dict(batch=item['batch'],seq=item['seq'],id=item['id'],
                    arm=item['arm'],entry=item['entry'],heat=item['heat'],
                    reason='unmatched_'+(kind if group['A'] else 'A')))
    combined = defaultdict(list)
    for r in tables['pairs']:
        combined[r['build'],r['id'],r['arm'],r['heat'],r['entry'],r['window']].append(r)
    for (build,i,arm,h,kind,label), rows in sorted(combined.items()):
        usable = [r for r in rows if r['usable']]
        out = dict(build=build,id=i,arm=arm,heat=h,comparison='A-'+kind,window=label,
                   pairs=len(rows),usable=len(usable),evidence='repeat' if len(usable)>=3 else 'limited')
        for key in (k for k in (usable[0] if usable else {}) if k.startswith('gain_')):
            vals = [r[key] for r in usable if key in r]
            out[key] = median(vals) if len(vals) == len(usable) else None
        tables['summary'].append(out)


def collect(paths, manifest=None):
    cycles = {}
    if manifest:
        with manifest.open() as f:
            for m in csv.DictReader(f):
                digest=m['flight_sha256']
                check(digest not in cycles and int(m['cycle'])>0, 'ambiguous cycle manifest')
                cycles[digest]=m
    names = 'runs entries windows events crossings pairs summary failures'.split()
    tables = {name:[] for name in names}
    records, seen = [], set()
    errors = (OSError, ValueError, KeyError, TypeError, OverflowError, csv.Error)
    for path in paths:
        batch = path.name
        try:
            data = path/'data'
            raw = (data/'flight.csv').read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            check(batch not in seen and digest not in seen, 'duplicate_batch_or_data')
            seen.update([batch,digest])
            rows = csv_rows(raw)
            missing = set(REQUIRED + NUMBERS + TIMES + COUNTS)-rows[0].keys()
            check(not missing, 'missing fields '+' '.join(sorted(missing)))
            meta = json.loads((path/'run.json').read_text()) if (path/'run.json').is_file() else {}
            build = str(meta.get('build','unknown'))
            cycle = meta.get('cycle')
            if manifest:
                source = cycles.get(digest)
                check(source and source['run']==meta.get('run') and source['entry']==meta.get('entry'), 'cycle manifest mismatch')
                cycle=int(source['cycle'])
            check(cycle is not None or build != '191', 'missing cycle, pass --cycles with the flight digests')
            sides = {}
            side_raw = None
            if (data/'entrance.csv').is_file():
                side_raw = (data/'entrance.csv').read_bytes()
                for side in csv_rows(side_raw):
                    seq = int(side['entry_seq'])
                    check(seq not in sides, f'duplicate entrance seq={seq}')
                    sides[seq] = side
            for line,row in enumerate(rows,2):
                row['line'] = line
            groups = [(k,list(g)) for k,g in groupby(rows,lambda q:int(q['entry_seq']))]
            ids = [g[0]['id'] for _,g in groups]
            issues = []
            if [k for k,g in groups] != list(range(len(groups))):
                issues.append('entry_sequence')
            if sides and set(sides) != {k for k,g in groups}:
                issues.append('entrance_sequences')
            planned = meta.get('ids',meta.get('shots',ids))
            if isinstance(planned,str):
                planned = planned.split(',')
            if [int(i) for i in planned] != [int(i) for i in ids]:
                issues.append('planned_ids')
            if meta.get('entry') in ('A','B','C') and meta['entry'] != rows[0]['entry']:
                issues.append('planned_entry')
            arm = meta.get('arms',meta.get('arm'))
            if build == '191':
                lines = (path/'launch.log').read_text(errors='replace').splitlines()
                check(meta.get('mode')=='entry' and meta.get('far_leg') == 9 and arm in ('A','D'), 'entry settings')
                check(f"Duo entrance kind={meta['entry']} arm={arm} far=9 shots={len(ids)}" in lines and
                      f"Duo start mode=timing run={meta['run']} legs={len(ids)}" in lines and
                      f"Duo done rows={len(rows)} interrupted=false" in lines, 'entry log disagreement')
                check('SkyArc A1 Metal hardware RT • 4947196 triangles' in lines and
                      any('Apple A20 Pro GPU' in q for q in lines) and not any('RT OFF' in q for q in lines), 'RT scene')
                check(all((float(q['x']),float(q['z']))==(-7780.,4410.) for q in rows if q['enter_phase']=='P'), 'park location')
            if arm in ('A','D') and arm != rows[0]['variant']:
                issues.append('planned_arm')
            if len({q['entry'] for q in rows}) != 1 or len({q['variant'] for q in rows}) != 1:
                issues.append('run_identity')
            tables['runs'].append(dict(batch=batch, build=build, source=str(path.resolve()), entries=len(groups),
                frames=len(rows), flight_sha256=digest, side_sha256=hashlib.sha256(side_raw).hexdigest() if side_raw else ''))
            previous = None
            for seq, group in groups:
                entry_issues = issues.copy()
                try:
                    # Link neighbouring entries for audit only. Never put this
                    # gap into either entry's display interval distribution.
                    visible = [q for q in group if ticks(q['present_s']) > 0]
                    if previous and visible:
                        first = visible[0]
                        request = ticks(first['request_s'])
                        x,y = ticks(previous['present_s']), ticks(first['present_s'])
                        tables['crossings'].append(dict(batch=batch, build=build, seq=seq, id=first['id'],
                            entry=first['entry'], arm=first['variant'], previous_line=previous['line'], line=first['line'],
                            from_ms=(x-request)/MS, to_ms=(y-request)/MS, gap_ms=(y-x)/MS, boundaries='entry'))
                        if y <= x:
                            entry_issues.append('entry_clock')
                    previous = visible[-1] if visible else None
                    record = analyze(group,batch,build,sides.get(seq),tables,entry_issues)
                    record[0]['cycle']=cycle
                    records.append(record)
                except errors as exc:
                    tables['failures'].append(dict(batch=batch, seq=seq, id=group[0]['id'], reason=str(exc)))
        except errors as exc:
            tables['failures'].append(dict(batch=batch, reason=str(exc)))
    compare(records,tables)
    return tables


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('-o','--out',type=Path,required=True)
    parser.add_argument('--cycles',type=Path)
    parser.add_argument('runs',type=Path,nargs='+')
    args = parser.parse_args()
    if args.out.exists() or any(p.resolve() in args.out.resolve().parents for p in args.runs):
        parser.error('select a fresh output path outside the raw captures')
    tables = collect(args.runs, args.cycles)
    args.out.mkdir(parents=True,exist_ok=False)
    for label,rows in tables.items():
        fields = list(dict.fromkeys(k for r in rows for k in r))
        if not fields:
            fields = ['batch','reason'] if label == 'failures' else ['id','arm','entry']
        with (args.out/(label+'.csv')).open('x', newline='', encoding='utf-8') as fd:
            writer = csv.DictWriter(fd,fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    print(' '.join(f'{name}={len(rows)}' for name,rows in tables.items()))
    for row in tables['entries']:
        print(row['batch'],row['seq'],row['id'],row['entry'],row['arm'],'heat',row['heat'],
              'wait_ms',row['first_wait_ms'],'worst full/steady',row['full_worst_1s'],
              row['steady_worst_1s'],row['reason'])
    for row in tables['failures']:
        print('CHECK',row.get('batch',row.get('A_batch')),row.get('seq',row.get('A_seq')),row['reason'])
    return 0 if any(r['usable'] for r in tables['entries']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
