"""FX13. Read saved Duo traces only. No renderer, device, network or mutable reducer."""
import argparse
import csv
import hashlib
import io
import json
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from itertools import groupby
from pathlib import Path
from statistics import median

JOB = Path(__file__).resolve().parent
SPRINT = JOB.parents[1]
MODES = ('timing', 'city', 'shock')
PERIOD = ('白天', '黄昏', '暮光', '夜间')
SCENE = '掠海进场 南部半岛 城区拉升 湖畔滚转 北城回航 低密度住宅 高楼商业区 林地低飞 高海拔山脊 高山湖面 千米海岛远景 海城全景 高楼与住宅远景 跨音速加速'.split()
LENGTH = (9, 8, 6, 5, 8, 5, 7, 5, 5, 5, 5, 5, 5, 12)
CITY = (2, 3, 4, 5, 6, 7, 12, 13)
CORE = (6, 7)
GROUPS = {'all': tuple(range(1, 15)), 'city': CITY,
          'other': (1, 8, 9, 10, 11, 14), 'core': CORE}
LEGACY = {'all': '全航线', 'city': '城市', 'core': '住宅与高楼'}
PHASES = ('0-0.2', '0.2-0.5', 'steady')
HZ = 100_000_000  # 8 decimal places: 1 tick = 10 ns
MS = HZ // 1000
LONG = 335 * MS // 10  # Duo over_33ms_pct actually uses >33.5 ms
FILES = ('run.json', 'data/flight.csv', 'data/results.csv')


def check(ok, message):
    if not ok:
        raise ValueError(message)


def ticks(s):
    v = Decimal(s) * HZ
    check(v.is_finite() and v == v.to_integral_value(), 'bad timestamp ' + str(s))
    return int(v)


def stamp(t):
    return format(Decimal(t) / HZ, '.8f')


def leg(s):
    return (int(s) - 1) % 14 + 1


def phase(t):
    return PHASES[int(t >= HZ // 5) + int(t >= HZ // 2)]


def rank(xs, q):
    # Historical nearest rank. Never round intervals before selecting the tail.
    return sorted(xs)[(q * len(xs) - 1) // 100] if xs else None


def rows(data):
    reader = csv.DictReader(io.StringIO(data.decode('utf-8-sig'), newline=''), strict=True)
    check(reader.fieldnames and len(set(reader.fieldnames)) == len(reader.fieldnames),
          'empty or repeated CSV columns')
    for row in reader:
        check(None not in row and None not in row.values(), f'partial CSV row {reader.line_num}')
        yield row


@dataclass
class Frame:
    line: int
    id: str
    period: int
    t: int
    p: int
    start: int
    end: int
    heat: int
    stream: int
    skips: int
    wait: float
    cpu: float
    enc: float
    hud: float
    alloc: int
    mach: str

    @property
    def gpu(self):
        return self.end - self.start


def parse(meta, data, run, mode, build):
    ids = meta['ids']
    check((meta['build'], meta['mode'], meta['run']) == (build, mode, run), 'run identity')
    allowed = [f'{n:02}' for n in range(1, 57)
               if mode == 'timing' or leg(n) in (CORE if mode == 'city' else (14,))]
    check(ids and ids == [s for s in allowed if s in ids], 'bad ids/order for mode')
    mist = (None, 'direct', 'clear').index(meta['mist_test'])
    config = (4, 0, 0, 1, 1, 1, 1536, 1081, 2853, 2007, mist,
              int(meta['full_mirror']), int(meta['weather']))
    keys = 'status interrupted low_power quality rt fx w h out_w out_h mist_test full_mirror weather'.split()
    legs = {}
    last = 0
    for line, r in enumerate(rows(data), 2):
        s = r['id']
        n = leg(s)
        f = Frame(line, s, int(r['period']), ticks(r['t']), ticks(r['present_s']),
                  ticks(r['gpu_start_s']), ticks(r['gpu_end_s']), int(r['thermal']),
                  int(r['streaming']), int(r['skips']), float(r['drawable_ms']),
                  float(r['cpu_ms']), float(r['encode_ms']), float(r['hud_ms']),
                  int(r['allocated_bytes']), r['mach'])
        check(s in ids and f.period == (int(s) - 1) // 14 and r['scene'] == SCENE[n - 1]
              and int(r['city']) == (n in CITY), f'route identity at line {line}')
        check(tuple(int(r[k]) for k in keys) == config, f'status/settings changed at line {line}')
        check(f.heat in range(4) and f.stream in (0, 1) and f.skips >= 0 and f.alloc >= 0 and
              all(0 <= v < float('inf') for v in (f.wait, f.cpu, f.enc, f.hud, float(f.mach))),
              f'bad telemetry at line {line}')
        check(0 < f.start < f.end, f'invalid GPU timestamps at line {line}')
        part = legs.setdefault(s, [])
        check(not part or (part[-1].line == line - 1 and part[-1].t < f.t),
              f'repeated or unordered leg at line {line}')
        check((-2 * HZ if n not in (2, 3, 4, 5) else 0) <= f.t < LENGTH[n - 1] * HZ,
              f'local clock out of range at line {line}')
        part.append(f)
        if f.t >= 0:
            check(f.p > last, f'missing/repeated/reversed presentation at line {line}')
            last = f.p
    check(list(legs) == ids, 'incomplete route')
    formal = {s: [f for f in a if f.t >= 0] for s, a in legs.items()}
    for s, a in formal.items():
        check(len(a) >= 2 and a[-1].p - a[0].p >= HZ, 'short formal leg ' + s)
        check(a[0].t < HZ and a[-1].t >= (LENGTH[leg(s) - 1] - 1) * HZ,
              'truncated endpoints ' + s)
    return legs, formal


def sliding(a):
    """All complete (p, p+1 s] windows, including zero-frame windows."""
    times = [f.p for f in a]
    for i, p in enumerate(times):
        if p + HZ > times[-1]:
            break
        j = bisect_right(times, p + HZ, lo=i + 1)
        yield j - i - 1, i, j


def window_data(a, w):
    count, i, j = w
    f, last = a[i], a[j - 1]
    nxt = a[j] if j < len(a) else None
    shown = a[i+1:j]
    gaps = [y.p - x.p for x, y in zip(a[i:j], shown)]
    return dict(worst_1s=count, below30_frames=max(0, 30 - count),
                window_slow=sum(d > LONG for d in gaps),
                window_skips=sum(y.skips for y in shown),
                window_long_wait=sum(y.wait > 33.5 for y in shown),
                window_stream=sum(y.stream for y in shown),
                window_gpu_prev_overlap=sum(overlap(x, y) > 0 for x, y in zip(a[i:j], shown)),
                window_heat_start=f.heat, window_heat_last=last.heat,
                trailing_ms=(f.p + HZ - last.p) / MS,
                start_id=f.id, start_line=f.line, start_t=stamp(f.t), start_s=stamp(f.p),
                end_s=stamp(f.p + HZ), last_id=last.id, last_line=last.line,
                last_t=stamp(last.t), next_id=nxt.id if nxt else None,
                next_t=stamp(nxt.t) if nxt else None, next_s=stamp(nxt.p) if nxt else None)


def gpu_coverage(a):
    """Union of command lifetimes, and wall time covered by at least two."""
    events = sorted(e for f in a for e in ((f.start, 1), (f.end, -1)))
    busy = multi = depth = peak = 0
    prev = events[0][0]
    for at, change in events:
        if depth:
            busy += at - prev
        if depth > 1:
            multi += at - prev
        depth += change
        peak = max(peak, depth)
        prev = at
    return busy, multi, peak


def overlap(x, y):
    return max(0, min(x.end, y.end) - max(x.start, y.start))


def measure(parts, previous=None):
    """parts are disjoint observed spans. Phase gaps belong to the arrival frame."""
    frames = [f for a in parts for f in a]
    if not frames:
        return dict(frames=0, intervals=0)
    pairs = ([(previous[f.line], f) for f in frames if f.line in previous] if previous is not None
             else [(x, y) for a in parts for x, y in zip(a, a[1:])])
    gaps = [y.p - x.p for x, y in pairs]
    seconds = sum(gaps) / HZ
    slow = [y for (x, y), gap in zip(pairs, gaps) if gap > LONG]
    waits = [f for f in frames if f.wait > 33.5]
    gpu = [f.gpu for f in frames]
    hud = [f.hud for f in frames if f.hud > 0]
    thermal = [f.heat for f in frames]
    stream = sum(f.stream for f in frames)
    busy, multi, peak = gpu_coverage(frames)
    result = dict(frames=len(frames), intervals=len(gaps), seconds=seconds,
                  fps=len(gaps) / seconds if gaps else None,
                  p50=rank(gaps, 50) / MS if gaps else None,
                  p95=rank(gaps, 95) / MS if gaps else None,
                  p99=rank(gaps, 99) / MS if gaps else None,
                  longest=max(gaps) / MS if gaps else None,
                  over_33ms_pct=len(slow) * 100 / len(gaps) if gaps else None,
                  over_33_5=len(slow), over_30fps_budget=sum(d * 30 > HZ for d in gaps),
                  over_50=sum(d > 50 * MS for d in gaps),
                  skipped=sum(f.skips for f in frames), missing=0, bad_gpu=0,
                  thermal_first=thermal[0], thermal_last=thermal[-1],
                  thermal_min=min(thermal), thermal_max=max(thermal),
                  streaming=stream, streaming_pct=100 * stream / len(frames),
                  stream_gap_pct=100 * sum((y.p - x.p) * y.stream for x, y in pairs) / sum(gaps)
                  if gaps else None,
                  drawable_p95=rank([f.wait for f in frames], 95),
                  drawable_max=max(f.wait for f in frames), long_wait=len(waits),
                  long_wait_stream=sum(f.stream for f in waits),
                  slow_stream=sum(f.stream for f in slow),
                  slow_long_wait=sum(f.wait > 33.5 for f in slow),
                  slow_long_wait_stream=sum(f.stream for f in slow if f.wait > 33.5),
                  gpu_med=median(gpu) / MS, gpu_p95=rank(gpu, 95) / MS,
                  gpu_p99=rank(gpu, 99) / MS, gpu_union_ms=busy / MS,
                  gpu_multi_ms=multi / MS, gpu_multi_pct=100 * multi / busy,
                  gpu_peak_inflight=peak,
                  gpu_prev_overlap=sum(overlap(x, y) > 0 for x, y in pairs),
                  slow_prev_overlap=sum(overlap(x, y) > 0 and y.p - x.p > LONG for x, y in pairs),
                  long_wait_prev_overlap=sum(overlap(x, y) > 0 and y.wait > 33.5 for x, y in pairs),
                  cpu_p95=rank([f.cpu for f in frames], 95),
                  encode_p95=rank([f.enc for f in frames], 95), hud_p95=rank(hud, 95) or 0,
                  peak_mib=max(f.alloc for f in frames) / 1048576)
    wins = [(count, a[i].line, a, i, j) for a in parts for count, i, j in sliding(a)]
    if wins:
        count, _, a, i, j = min(wins, key=lambda w: w[:2])
        result.update(window_data(a, (count, i, j)), tied_windows=sum(w[0] == count for w in wins))
    if gaps:
        x, y = pairs[gaps.index(max(gaps))]
        result.update(longest_id=y.id, longest_line=y.line, longest_t=stamp(y.t))
    return result


def trace(a):
    for i, f in enumerate(a):
        x = a[i - 1] if i else None
        gap = f.p - x.p if x else None
        yield dict(id=f.id, line=f.line, t=stamp(f.t), phase=phase(f.t),
                   mach=f.mach, present_s=stamp(f.p), gap_ms=gap / MS if x else None,
                   over_33_5=int(gap > LONG) if x else None, skipped=f.skips,
                   drawable_ms=f.wait, long_wait=int(f.wait > 33.5),
                   streaming=f.stream, thermal=f.heat, gpu_ms=f.gpu / MS,
                   gpu_start_s=stamp(f.start), gpu_end_s=stamp(f.end),
                   gpu_prev_overlap_ms=overlap(x, f) / MS if x else None,
                   gpu_in_gap_ms=max(0, min(f.p, f.end) - max(x.p, f.start)) / MS if x else None,
                   gpu_end_to_present_ms=(f.p - f.end) / MS,
                   cpu_ms=f.cpu, encode_ms=f.enc, hud_ms=f.hud)


def focus(a, emit):
    """Sun-period equivalents of 26/27/28. Never substitute fixed-step poses."""
    n = leg(a[0].id)
    if n not in (12, 13, 14):
        return
    windows = list(sliding(a))
    low = min(windows)
    for w in windows:
        info = window_data(a, w)
        info['presented_1s'] = info.pop('worst_1s')
        emit('windows', dict(id=a[0].id, is_min=int(w[0] == low[0]), **info))

    prev = {y.line: x for x, y in zip(a, a[1:])}

    def segment(label, b):
        if not b:
            return
        anchor = prev.get(b[0].line)
        emit('local', dict(id=b[0].id, section=label, first_t=stamp(b[0].t),
                           last_sample_t=stamp(b[-1].t), first_line=b[0].line,
                           last_sample_line=b[-1].line, anchor_line=anchor.line if anchor else None,
                           **measure([b], prev)))

    # Local pose-time selections, distinct from continuous one-second display windows.
    for second, group in groupby(a, lambda f: f.t // HZ):
        segment(f't_{second:02}_{second+1:02}', list(group))
    photo = ticks({12: '2.3', 13: '2.5', 14: '7.85'}[n])
    segment('photo_pm0.5', [f for f in a if photo - HZ // 2 <= f.t < photo + HZ // 2])
    if n == 14:
        segment('shock_7.8_9.1', [f for f in a if 78 * HZ // 10 <= f.t < 91 * HZ // 10])
        cross = next((f.t for f in a if Decimal(f.mach) >= 1), None)
        if cross is not None:
            segment('mach1_pm0.5', [f for f in a if cross - HZ // 2 <= f.t < cross + HZ // 2])
    if len(a) > 30:
        i = max(range(len(a) - 30), key=lambda k: a[k + 30].p - a[k].p)
        segment('slowest_30_intervals', a[i+1:i+31])


LEGACY_FIELDS = ('seconds frames fps worst_1s p50 p95 p99 longest over_33ms_pct gpu_med '
                 'gpu_p95 cpu_p95 encode_p95 hud_p95 drawable_p95 thermal_min thermal_max '
                 'peak_mib streaming_pct skipped missing bad_gpu').split()


def audit(expected, data):
    """Compare only fields produced by the historical reducer. Keep both city keys."""
    seen = set()
    for line, r in enumerate(rows(data), 2):
        key = (r['id'], r['period'], r['scene'])
        d = expected.get(key)
        why = []
        if key in seen:
            why.append('duplicate')
        seen.add(key)
        if not d:
            why.append('unexpected key')
        else:
            for field in LEGACY_FIELDS:
                v = Decimal(r[field])
                if not v.is_finite() or abs(v - Decimal(str(d[field]))) > Decimal('0.000500001'):
                    why.append(f"{field}={r[field]} vs {d[field]}")
        yield dict(id=key[0], period=key[1], scene=key[2], results_line=line,
                   match=int(not why), issue=' | '.join(why))
    for s, p, name in sorted(set(expected) - seen):
        yield dict(id=s, period=p, scene=name, results_line=None, match=0, issue='missing key')


def summarize(meta, legs, formal, results):
    tables = defaultdict(list)
    expected = {}
    previous = {y.line: x for a in formal.values() for x, y in zip(a, a[1:])}
    for period in sorted({a[0].period for a in formal.values()}):
        label = PERIOD[period]
        selected = {s: a for s, a in formal.items() if a[0].period == period}

        def emit(table, fields):
            tables[table].append(dict(period=label, **fields))

        for s, a in selected.items():
            for row in trace(a):
                emit('trace', row)
            for k, (h, group) in enumerate(groupby(a, lambda f: f.heat), 1):
                b = list(group)
                emit('heat', dict(id=s, span=k, heat=h, first_t=stamp(b[0].t),
                                  last_sample_t=stamp(b[-1].t), **measure([b], previous)))
            focus(a, emit)

        for scope, allowed in list(GROUPS.items()) + [(s, (leg(s),)) for s in selected]:
            ids = [s for s in selected if leg(s) in allowed]
            if not ids:
                continue
            name = LEGACY.get(scope) or ('其余六段' if scope == 'other' else SCENE[leg(scope) - 1])
            head = dict(scope=scope, scene=name, ids='|'.join(ids), legs=len(ids),
                        target_legs=len(allowed), complete=int(len(ids) == len(allowed)),
                        initial_heat_incl_warm=legs[ids[0]][0].heat)
            parts = [selected[s] for s in ids]
            complete = measure(parts)
            emit('metrics', dict(**head, phase='full', **complete))
            if scope != 'other':
                expected[scope, label, name] = complete
            for ph in PHASES:
                pieces = [[f for f in a if phase(f.t) == ph] for a in parts]
                emit('metrics', dict(**head, phase=ph, **measure(pieces, previous)))

            # Only 01..05 (and their other-period equivalents) have no cut.
            if scope in ('all', 'city'):
                spans = []
                for a in parts:
                    if (spans and leg(a[0].id) in (2, 3, 4, 5)
                            and int(spans[-1][-1].id) + 1 == int(a[0].id)
                            and spans[-1][-1].line + 1 == a[0].line):
                        spans[-1].extend(a)
                    else:
                        spans.append(a.copy())
                emit('continuous', dict(**head, restored_marker_gaps=len(parts) - len(spans),
                                        **measure(spans)))
    city = [a for s, a in formal.items() if leg(s) in CITY]
    if city:
        expected['city', '合计', '城市'] = measure(city)
    tables['audit'] = list(audit(expected, results))
    prefix = dict(build=meta['build'], run=meta['run'], mode=meta['mode'])
    return {k: [{**prefix, **r} for r in v] for k, v in tables.items()}


def analyze(path, build):
    mode = path.name.split('-')[0]
    info = dict(build=build, run=path.name, mode=mode, source=str(path))
    try:
        raw = {}
        missing = []
        for name in FILES:
            item = path / name
            check(item.resolve().is_relative_to(path.resolve()), 'external input link')
            if not item.is_file() or not item.stat().st_size:
                missing.append(name)
                continue
            raw[name] = item.read_bytes()
            info[Path(name).stem + '_sha256'] = hashlib.sha256(raw[name]).hexdigest()
        if missing:
            return dict(info, status='pending', issue='missing ' + ','.join(missing)), {}
        meta = json.loads(raw[FILES[0]])
        legs, formal = parse(meta, raw[FILES[1]], path.name, mode, build)
        warm = [f for a in legs.values() for f in a if f.t < 0]
        timed = [f for a in formal.values() for f in a]
        info.update(ids='|'.join(legs), mist_test=meta['mist_test'] or 'normal',
                    full_mirror=meta['full_mirror'], weather=meta['weather'],
                    q_rt_fx='1/1/1', pixels='1536x1081->2853x2007',
                    warm_frames=len(warm), warm_no_present=sum(f.p <= 0 for f in warm),
                    warm_skips=sum(f.skips for f in warm), formal_frames=len(timed),
                    initial_heat_incl_warm=next(iter(legs.values()))[0].heat,
                    first_heat=timed[0].heat, last_heat=timed[-1].heat,
                    heat_path='>'.join(str(h) for h, _ in groupby(timed, lambda f: f.heat)))
        tables = summarize(meta, legs, formal, raw[FILES[2]])
        errors = sum(not r['match'] for r in tables['audit'])
        info.update(status='mismatch' if errors else 'ok', audit_rows=len(tables['audit']),
                    issue=f'{errors} results rows differ' if errors else '')
        return info, tables
    except (OSError, ValueError, KeyError, TypeError, csv.Error, InvalidOperation, OverflowError) as e:
        return dict(info, status='invalid', issue=str(e)), {}


def write_table(dest, data):
    columns = dict.fromkeys(k for row in data for k in row)
    with dest.open('x', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        for d in data:
            w.writerow({k: round(v, 8) if isinstance(v, float) else v for k, v in d.items()})


def overview(output, build):
    """Readable per-run index. Do not pool replicates or include an unverified run."""
    yield f'# FX13 · Build {build}' + (' · 仅历史校验' if build == 216 else '')
    yield ''
    yield '按图号切段，热级为系统采样。短段仅表示已覆盖的航段。单趟描述不判断收益。'
    yield '以下单位为毫秒。慢间隔和长等待分别取上屏间隔、取 drawable 等待超过 33.5 毫秒的次数。'
    yield 'GPU 重叠为至少两个命令缓冲同时在途的时长占命令在途并集的比例。'
    yield ''
    for r in output.get('runs', []):
        yield '## ' + r['run']
        yield ''
        if r['status'] != 'ok':
            yield f"{r['status']} · {r['issue']}"
            yield ''
            continue
        yield (f"正式 {r['formal_frames']} 帧，热级 {r['heat_path']}。预滚 {r['warm_frames']} 帧，"
               f"其中 {r['warm_no_present']} 帧无上屏时间，{r['warm_skips']} 次绘制被拒。")
        yield ''
        yield '| 时段 | 范围 | 航段数 | FPS | P95 | P99 | 最慢秒帧数 | 起点图号 / 局部秒 | 慢间隔 | 拒绘 | 长等待 | 流送帧 | GPU 重叠 | 初末热 |'
        yield '|---|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---|'
        for d in output['metrics']:
            if d['run'] != r['run'] or d['phase'] != 'full':
                continue
            label = {'city': '城区', 'other': '其他', 'all': '所测航段', 'core': '住宅与高楼'}
            name = label.get(d['scope'], d['scope'] + ' ' + d['scene'])
            yield (f"| {d['period']} | {name} | {d['legs']}/{d['target_legs']} | {d['fps']:.3f} "
                   f"| {d['p95']:.5f} | {d['p99']:.5f} | {d['worst_1s']} | {d['start_id']} / "
                   f"{float(d['start_t']):.5f} | {d['over_33_5']} | {d['skipped']} | {d['long_wait']} "
                   f"| {d['streaming']} | {d['gpu_multi_pct']:.2f}% | {d['thermal_first']}→{d['thermal_last']} |")
        yield ''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--build', default=217, choices=(216, 217), type=int,
                   help='217 by default. 216 runs only in explicit historical mode.')
    p.add_argument('--output', '--out', '-o', required=True, type=Path,
                   help='New empty directory under FX13. Relative paths start at FX13.')
    args = p.parse_args()
    root = SPRINT / f'phone{args.build}'
    target = (JOB / args.output).resolve()
    if (not target.is_relative_to(JOB) or target == JOB or
            (target.exists() and (not target.is_dir() or any(target.iterdir())))):
        p.error('choose a new or empty folder inside FX13')
    if not root.is_dir():
        p.error(f'no input folder {root}')
    paths = sorted((d for mode in MODES for d in root.glob(f'{mode}-{args.build}-*')
                    if d.is_dir() and not d.is_symlink()),
                   key=lambda d: (d.name.split('-', 2)[2], d.name))
    output = defaultdict(list)
    for path in paths:
        info, tables = analyze(path, args.build)
        print(info['run'], info['status'], info['issue'])
        output['runs'].append(info)
        for name, records in tables.items():
            output[name].extend(records)
    target.mkdir(parents=True, exist_ok=True)
    manifest = dict(build=args.build, historical=args.build == 216, source=str(root),
                    script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                    modes={mode: [d.name for d in paths if d.name.startswith(mode + '-')] for mode in MODES},
                    row_counts={k: len(v) for k, v in output.items()})
    for name, data in output.items():
        write_table(target / (name + '.csv'), data)
    with (target / 'summary.md').open('x', encoding='utf-8') as f:
        f.write('\n'.join(overview(output, args.build)))
    with (target / 'manifest.json').open('x') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print('Output', target, manifest['row_counts'])
    if any(r['status'] in ('invalid', 'mismatch') for r in output['runs']):
        return 1
    return 0 if any(r['status'] == 'ok' for r in output['runs']) else 2


if __name__ == '__main__':
    raise SystemExit(main())
