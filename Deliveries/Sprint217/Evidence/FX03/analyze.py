#!/usr/bin/env python3
"""Analyze completed fly.py blocks. No rendering, no mutation of input files.

python3 -B analyze.py --tag review1 /path/to/runs/AA-* /path/to/runs/B-*
python3 -B analyze.py --tag review2  # all completed FX03 runs
"""
import argparse
import collections
import csv
import json
from pathlib import Path
import re
import statistics as st

from fly import (HERE, ORDERS, COMMAND, CWD, digest, parse, read_frames, read_probe,
                 require, save, switches)


def read_json(path):
    return json.loads(path.read_text())


def read_block(path):
    hashes = read_json(path / 'ok')['sha256']
    require(digest(path / 'inputs.json') == hashes['inputs.json'], f'changed manifest {path}')
    meta = read_json(path / 'inputs.json')
    plan = parse(meta['spec'], meta['probe'])
    require(path.name == plan['block'] and all(meta[k] == v for k, v in plan.items()), path)
    require(meta['aircraft'] == 'Arc07' and meta['build'] == 217 and meta['size'] == [2853, 2007]
            and meta['command'] == COMMAND and meta['cwd'] == str(CWD)
            and meta['slots'] == [switches(plan, s) for s in range(4)], f'wrong protocol {path}')
    slots = []
    for slot, arm in enumerate(meta['order']):
        sub = path / f'{slot}{arm}'
        files = ['raw.csv', 'log', 'diff.csv'] + (['stream.csv'] if meta['probe'] else [])
        for name in files:
            p = sub / name
            require(digest(p) == hashes[str(p.relative_to(path))], f'changed {p}')
        frames = read_frames(sub / 'raw.csv', plan, slot)
        if plan['probe']:
            read_probe(sub / 'stream.csv', frames)
        slots.append(frames)
    return meta, slots


def pct(values, p=0.99):
    x = sorted(values)
    t = p * (len(x)-1)
    j = int(t)
    return x[j] + (x[min(j+1, len(x)-1)] - x[j]) * (t-j)


def phases(key, ticks):
    grid = [i for i in ticks if i >= 0]
    yield 'measured', grid
    if isinstance(key, int) and key % 14 == 0:
        yield 'i234_273', list(range(234, 274))
    yield 'first200', grid[:6]
    yield 'next300', grid[6:15]
    yield 'steady', grid[15:]


def arm_pair(values, order):
    return tuple(st.mean(x for a, x in zip(order, values) if a == c) for c in 'AB')


def drift(a, b):
    # Compare integer nanosecond totals. All four slots share this pose grid.
    return abs(a - b) / min(a, b)


def run_stats(leg, indices):
    frames = [leg[i] for i in indices]
    gpu = [r['gpu_ms'] for r in frames]
    cpu = [r['encode_ms'] for r in frames]
    j = max(range(len(gpu)), key=gpu.__getitem__)
    peak = {}
    if len(indices) >= 30:
        first = max(range(len(gpu)-29), key=lambda i: sum(gpu[i:i+30]))
        peak = dict(worst30_i=indices[first], worst30_ms=sum(gpu[first:first+30]))
    return dict(n=len(gpu), gpu_mean=st.mean(gpu), gpu_p95=pct(gpu,.95), gpu_p99=pct(gpu),
                gpu_max=gpu[j], max_i=indices[j], encode_p50=st.median(cpu),
                encode_p95=pct(cpu,.95), allocated_peak=max(int(r['allocated']) for r in frames),
                pending=sum(r['pending'] == 'true' for r in frames),
                skipped=sum(int(r['skip']) for r in frames), **peak)


def window_rows(poses, indices):
    # Sum elapsed GPU times of consecutive simulation ticks, never disparate stages.
    for first in range(len(indices)-29):
        ticks = indices[first:first+30]
        require(ticks[-1]-ticks[0] == 29, 'non-contiguous window')
        left, right = zip(*(poses[i] for i in ticks))
        a, b = sum(left), sum(right)
        yield dict(first_i=ticks[0], last_i=ticks[-1], sum30_a=a, sum30_b=b,
                   gain30_ms=a-b, p99_a=pct(left), p99_b=pct(right),
                   paired_slowdown_p99=pct([y-x for x,y in zip(left,right)]))


def inspect(meta, slots, outputs, pool):
    order = meta['order']
    heat = {r['heat'] for slot in slots for leg in slot.values() for r in leg.values()}
    common = dict(block=meta['block'], pair=meta['pair'], order=order,
                  heat='/'.join(map(str, sorted(heat))), probe=int(meta['probe']))
    # Keep different replay histories, executable versions, source libraries and thermal
    # classes separate. Only the right arm may change when looking up a null control.
    context = tuple(meta[k] for k in ('binary', 'route', 'protocol', 'scene', 'geometry', 'runner'))
    context += (meta['frozen']['hardware.metal'], tuple(meta['ids']), common['heat'])
    left = meta['control']['hardware.metal'], meta['sea'][0]
    right = meta['sources']['hardware.metal'], meta['sea'][1]
    for ident in meta['ids']:
        legs = [slot[ident] for slot in slots]
        ticks = list(legs[0])
        require(all(list(leg) == ticks for leg in legs), f'pose mismatch {ident}')
        poses = {i: arm_pair([leg[i]['gpu_ms'] for leg in legs], order) for i in ticks}
        for slot, leg in enumerate(legs):
            r = dict(**common, id=ident, pass_index=slot, arm=order[slot])
            for phase, ii in [('with_preroll', ticks), *phases(ident, ticks)]:
                outputs['passes'].append(dict(**r, phase=phase, **run_stats(leg, ii)))
            if isinstance(ident, int) and ident % 14 == 0:
                for i in range(234,274):
                    outputs['transonic'].append({**r, **leg[i]})
        for phase, indices in phases(ident, ticks):
            key = dict(**common, id=ident, phase=phase)
            totals = [sum(round(leg[i]['gpu_ms']*1e6) for i in indices) for leg in legs]
            means = [t/(len(indices)*1e6) for t in totals]
            outer, inner = drift(totals[0], totals[3]), drift(totals[1], totals[2])
            if phase == 'measured':
                full_drift = max(outer, inner)
            issues = []
            if len(heat) != 1 or not heat <= {0,1,2,3}:
                issues.append('heat')
            if full_drift >= .10:
                issues.append('leg_drift')
            if max(outer, inner) >= .10:
                issues.append('phase_drift')
            if meta['probe']:
                issues.append('probe')
            a, b = arm_pair(means, order)
            aa, bb = zip(*(poses[i] for i in indices))
            line = dict(**key, valid=int(not issues), reason='|'.join(issues), n=len(indices),
                        outer_drift=outer, inner_drift=inner,
                        **{f'slot{j}_ms': val for j, val in enumerate(means)},
                        a_ms=a, b_ms=b, gain_ms=a-b, gain_pct=100*(a-b)/a,
                        pose_p95_a=pct(aa,.95), pose_p95_b=pct(bb,.95),
                        pose_p99_a=pct(aa), pose_p99_b=pct(bb),
                        paired_slowdown_p99=pct([y-x for x,y in zip(aa,bb)]))
            if phase in ('measured', 'i234_273'):
                windows = list(window_rows(poses, indices))
                for row in windows:
                    outputs['windows'].append(dict(**key, valid=line['valid'], **row))
                for side in ('a', 'b'):
                    slow = max(windows, key=lambda x: x[f'sum30_{side}'])
                    # Record the opposite arm at the identical start tick as well.
                    line.update({f'at_{side}_worst_{k}': v for k, v in slow.items()})
            outputs['blocks'].append(line)
            if not issues:
                pool[context, ident, phase, left, right].append((line, legs, indices))


def enough(rows):
    return len(rows) >= 3 and {r[0]['order'] for r in rows} == set(ORDERS)


def summarize(pool, outputs):
    for (context, ident, phase, left, right), rows in pool.items():
        aa = pool.get((context, ident, phase, left, left), [])
        lines = [z[0] for z in rows]
        base = dict(pair=lines[0]['pair'], id=ident, phase=phase, heat=lines[0]['heat'],
                    blocks='|'.join(r['block'] for r in lines))
        a, b, gain = [st.median(r[k] for r in lines) for k in ('a_ms','b_ms','gain_ms')]
        noise = max((abs(r[0]['gain_ms']) for r in aa), default=None)
        floor = max(.5, .03*a, noise) if noise is not None else None
        status = 'insufficient'
        if left == right:
            status = 'control' if enough(rows) else 'control_insufficient'
        elif enough(rows) and enough(aa):
            status = 'noise'
            if gain > floor and all(r['gain_ms'] > 0 for r in lines):
                status = 'review_tail_visual'
            if -gain > floor and all(r['gain_ms'] < 0 for r in lines):
                status = 'regression'
        orders = collections.Counter(r['order'] for r in lines)
        summary = dict(**base, n=len(rows), abba=orders['ABBA'], baab=orders['BAAB'],
                       controls=len(aa), control_blocks='|'.join(r[0]['block'] for r in aa),
                       noise_max=noise, threshold_ms=floor,
                       a_ms=a, b_ms=b, gain_ms=gain, gain_pct=100*gain/a, screen=status)
        for arm in 'AB':
            raw = [leg[i]['gpu_ms'] for line, legs, ii in rows
                   for slot_arm, leg in zip(line['order'], legs) if slot_arm == arm
                   for i in ii]
            summary['raw_p99_'+arm.lower()] = pct(raw)
        for k in ('pose_p95_a','pose_p95_b','pose_p99_a','pose_p99_b','paired_slowdown_p99',
                  'at_a_worst_sum30_a','at_a_worst_sum30_b','at_b_worst_sum30_a','at_b_worst_sum30_b'):
            if k in lines[0]:
                summary[k] = st.median(r[k] for r in lines)
        outputs['summary'].append(summary)
        if phase not in ('measured', 'i234_273'):
            continue
        # p99 across repeated draws at exactly one pose. A small n is descriptive only.
        for i in rows[0][2]:
            times = {'A': [], 'B': []}
            for line, legs, _ in rows:
                for arm, leg in zip(line['order'], legs):
                    times[arm].append(leg[i]['gpu_ms'])
            x, y = times['A'], times['B']
            outputs['poses'].append(dict(**base, i=i, ms=round(1000*i/30), n_per_arm=len(x),
                                         a_p50=st.median(x), b_p50=st.median(y),
                                         a_p99=pct(x), b_p99=pct(y), p99_gain_ms=pct(x)-pct(y)))


def tables(out, outputs):
    for name, lines in outputs.items():
        if lines:
            fields = dict.fromkeys(k for row in lines for k in row)
            with (out / (name+'.csv')).open('x', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=fields)
                writer.writeheader()
                writer.writerows(lines)


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('paths', nargs='*', type=Path)
    cli.add_argument('--tag', required=True)
    cli.add_argument('--nora', action='append', nargs=5, default=[],
                     metavar=('ORDER','RUN0','RUN1','RUN2','RUN3'),
                     help='four chronological stock/nora *-2-time-* directories per block')
    args = cli.parse_args()
    require(re.fullmatch(r'[A-Za-z0-9_]+', args.tag), 'bad tag')
    paths = args.paths if args.paths or args.nora else sorted(
        p.parent for p in (HERE / 'runs').glob('*/ok'))
    require((paths or args.nora) and len(set(p.resolve() for p in paths)) == len(paths), 'no blocks / repeated block')
    pool, outputs, sources = collections.defaultdict(list), collections.defaultdict(list), {}
    for path in paths:
        meta, slots = read_block(path)
        key = digest(path / 'inputs.json')
        require(key not in sources, 'duplicate block')
        sources[key] = dict(path=str(path.resolve()), ok=digest(path / 'ok'))
        inspect(meta, slots, outputs, pool)
    for group in args.nora:
        from nora_input import read_nora
        meta, slots, evidence = read_nora(*group)
        require(not set(evidence).intersection(sources), 'reused Nora pass')
        sources.update(evidence)
        inspect(meta, slots, outputs, pool)
    summarize(pool, outputs)
    out = HERE / 'reports' / args.tag
    out.mkdir(parents=True)
    tables(out, outputs)
    scripts = {name:digest(Path(__file__).with_name(name))
               for name in (['analyze.py','fly.py'] + (['nora_input.py'] if args.nora else []))}
    save(out / 'index.json', dict(inputs=sources, scripts=scripts,
                                  rows={k:len(v) for k,v in outputs.items()}))
    print(out)
    for r in outputs['summary']:
        if r['phase'] in ('measured', 'i234_273'):
            print(r['pair'], r['id'], r['phase'], 'heat', r['heat'], 'valid', r['n'],
                  'gain_ms', round(r['gain_ms'], 4), r['screen'])


if __name__ == '__main__':
    main()
