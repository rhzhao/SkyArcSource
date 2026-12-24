#!/usr/bin/env python3
"""FX16. Offline Arc07 dusk q2 flight audit. Usage: python3 -B measure.py --out label"""
import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

from evidence import GRID, HERE, IDS, ORDERS, capture, require, sha

MS = 1_000_000
SCOPES = {str(leg): (leg,) for leg in IDS}
SCOPES.update(city2=(20, 21), city3=(27, 20, 21), city8=(27, 20, 21, 16, 17, 18, 19, 26),
              route11=IDS)
PHASES = dict(with_preroll=lambda i: True, measured=lambda i: i >= 0,
              first200=lambda i: 0 <= i < 6, next300=lambda i: 6 <= i < 15,
              steady=lambda i: i >= 15)
RANGES = {(scope, phase): tuple(j for j, (leg, i) in enumerate(GRID) if leg in legs and pred(i))
          for scope, legs in SCOPES.items() for phase, pred in PHASES.items()}
BAND = RANGES['28', 'band40'] = tuple(j for j, (leg, i) in enumerate(GRID)
                                     if leg == 28 and 234 <= i <= 273)
WINDOWS = {i: BAND[i-234:i-234+30] for i in range(234, 245)}
LAYERS = ('raw', 'p0')
FILTERS = ('observed', 'valid')


def pct(values, percent=99):
    # Type 7 on individual frame times, using an exact integer rank.
    if not values:
        return None
    a = sorted(values)
    k, r = divmod((len(a)-1)*percent, 100)
    return ((100-r)*a[k] + r*a[min(k+1, len(a)-1)])/(100*MS)


def drift(x, y):
    if not min(x, y):
        return None, True
    return abs(x-y)/min(x, y), 10*abs(x-y) >= min(x, y)


def drift_check(totals):
    outer, fail03 = drift(totals[0], totals[3])
    inner, fail12 = drift(totals[1], totals[2])
    return outer, inner, fail03 or fail12


def mask(frames):
    heats = {f.heat for f in frames}
    return len(heats) == 1 and heats <= {0, 1, 2, 3} and not any(f.pending for f in frames)


def keys(values):
    return '|'.join(str(v) for v in values)


class View:
    """A four-process block, always indexed in the original simulation grid."""
    def __init__(self, block):
        self.b = block
        heats = sorted({f.heat for slot in block.slots for f in slot})
        self.single = len(heats) == 1 and heats[0] in range(4)
        self.heat = str(heats[0]) if self.single else 'invalid_' + keys(heats) + '_' + block.key
        self.p0 = tuple(mask(ff) for ff in zip(*block.slots))
        self.common = dict(block=block.key, pair=block.pair, order=block.order, heat=self.heat)
        self.base = {}
        for leg in IDS:
            for layer in LAYERS:
                ii = self.keep(RANGES[str(leg), 'measured'], layer)
                self.base[leg, layer] = drift_check(self.sums(ii))
        self.trainable = self.single and not self.base[28, 'raw'][2] and not drift_check(self.sums(BAND))[2]
        self.costs = {i: sum(self.sums(indices)) for i, indices in WINDOWS.items()}

    def sums(self, ii):
        return [sum(slot[j].ns for j in ii) for slot in self.b.slots]

    def keep(self, indices, layer):
        return indices if layer == 'raw' else tuple(j for j in indices if self.p0[j])

    def poses(self):
        for j, (leg, i) in enumerate(GRID):
            ff = [s[j] for s in self.b.slots]
            yield dict(**self.common, serial=j+1, leg=leg, i=i, sim_ms=round(i*1000/30),
                       heat4=keys(f.heat for f in ff), pending4=keys(int(f.pending) for f in ff),
                       skip4=keys(f.skip for f in ff), p0=int(self.p0[j]),
                       **{f'slot{s}_ms': f.ns/MS for s, f in enumerate(ff)})


def select_window(target, views, policy):
    # Never consult the held-out timings or pending flags, even to replace a gap.
    train = [v for v in views if v.b.pair == 'AA' and v.b.key != target.b.key and
             v.single and v.heat == target.heat and (policy == 'observed' or v.trainable)]
    costs = {i: median([v.costs[i] for v in train]) for i in WINDOWS} if train else {}
    first = max(costs, key=costs.get) if costs else None  # earliest tied start
    detail = dict(**target.common, policy=policy, train=keys(v.b.key for v in train),
                  n_train=len(train), first=first, last=first+29 if first is not None else None,
                  reason='' if train else ('no_other_same_heat_AA' if target.single else 'block_heat'),
                  **{f'sum30_{i}_ms': costs[i]/(4*MS) if costs else None for i in WINDOWS})
    return train, detail


@dataclass
class Sample:
    row: dict
    frames: dict
    passes: list


def evaluate(v, scope, phase, layer, indices, policy='', train=(), first=None):
    b = v.b
    slow = phase == 'slow30'
    n_grid = 30 if slow else len(indices)
    ii = v.keep(indices, layer)
    n = len(ii)
    sums = v.sums(ii)
    outer, inner, drifted = drift_check(sums)
    reasons = []
    if not v.single:
        reasons.append('block_heat')
    if slow and any(not t.trainable for t in train):
        reasons.append('unfiltered_AA_training')
    if slow and first is None:
        reasons.append('no_independent_AA')
    elif slow and n != 30:
        reasons.append('gap_in_fixed30')
    if indices and not n:
        reasons.append('no_matching_frames')
    for leg in SCOPES[scope]:
        if n and not any(GRID[j][0] == leg for j in ii):
            reasons.append(f'missing_leg_{leg}')
        for test in (LAYERS if layer == 'p0' else ('raw',)):
            o, _, bad = v.base[leg, test]
            if bad:
                reasons.append(f'leg_{leg}_{test}_' + ('drift' if o is not None else 'empty'))
    if n and drifted:
        reasons.append('phase_drift')
    if layer == 'p0' and indices and drift_check(v.sums(indices))[2]:
        reasons.append('raw_phase_drift')
    if slow and first is not None:
        for test in (LAYERS if layer == 'p0' else ('raw',)):
            if drift_check(v.sums(v.keep(BAND, test)))[2]:
                reasons.append(f'band40_{test}_drift_or_empty')
    # A partial fixed window keeps individual P99s but never a 30-tick score.
    scoreable = n > 0 and (not slow or n == 30)
    base = dict(**v.common, scope=scope, phase=phase, layer=layer, policy=policy,
                first=first, train=keys(t.b.key for t in train), grid=n_grid, n=n,
                scoreable=int(scoreable), valid=int(scoreable and not reasons),
                reason=keys(reasons))
    frames = {'A': [], 'B': []}
    passes = []
    for s, (arm, slot) in enumerate(zip(b.order, b.slots)):
        xs = [slot[j].ns for j in ii]
        frames[arm].extend(xs)
        passes.append(dict(**base, slot=s, arm=arm, mean_ms=sums[s]/(MS*n) if n else None,
                           p95_ms=pct(xs, 95), p99_ms=pct(xs),
                           max_ms=max(xs)/MS if n else None,
                           pending=sum(slot[j].pending for j in ii),
                           skipped=sum(slot[j].skip for j in ii)))
    row = dict(**base, outer_drift=outer, inner_drift=inner, n_per_arm=2*n,
               n_p0=sum(v.p0[j] for j in indices) if indices else None,
               n_pending_any=sum(any(s[j].pending for s in b.slots) for j in indices) if indices else None,
               n_heat_mismatch_or_unknown=sum(
                   len({s[j].heat for s in b.slots}) != 1 or b.slots[0][j].heat not in range(4)
                   for j in indices) if indices else None)
    for arm, xs in frames.items():
        row[arm+'_ms'] = sum(xs)/(2*n*MS) if n else None
        row[arm+'_p99_ms'] = pct(xs)
        row[arm+'_skip'] = sum(p['skipped'] for p in passes if p['arm'] == arm)
        row[arm+'_sum30_ms'] = sum(xs)/(2*MS) if slow and scoreable else None
    row['gain_ms'] = (sum(frames['A'])-sum(frames['B']))/(2*n*MS) if scoreable else None
    row['gain_pct'] = 100*row['gain_ms']/row['A_ms'] if scoreable else None
    row['p99_gain_ms'] = row['A_p99_ms'] - row['B_p99_ms'] if scoreable else None
    row['gain30_ms'] = 30*row['gain_ms'] if slow and scoreable else None
    if slow and scoreable:
        refs = [t.costs[first]/(4*MS) for t in train if len(t.keep(indices, layer)) == 30]
        row['n_train_complete'] = len(refs)
        row['train_fixed30_ms'] = median(refs) if refs else None
        if refs and b.pair == 'AA':
            row['AA_holdout_minus_train30_ms'] = sum(sums)/(4*MS) - median(refs)
    return Sample(row, frames, passes)


def collect(views, tables):
    groups = defaultdict(list)
    for v in views:
        tables['poses'].extend(v.poses())
        if v.b.pair == 'AA':
            for i, ii in WINDOWS.items():
                tables['aa_windows'].append(dict(**v.common, first=i, last=i+29,
                    mean_sum30_ms=v.costs[i]/(4*MS), p0_n=len(v.keep(ii, 'p0')),
                    trainable=int(v.trainable), descriptive_peak=int(i == max(v.costs, key=v.costs.get))))
        for (scope, phase), ii in RANGES.items():
            for layer in LAYERS:
                sample = evaluate(v, scope, phase, layer, ii)
                groups[v.heat, scope, phase, layer, ''].append(sample)
        for policy in FILTERS:
            train, detail = select_window(v, views, policy)
            tables['selection'].append(detail)
            first = detail['first']
            for layer in LAYERS:
                sample = evaluate(v, '28', 'slow30', layer, WINDOWS.get(first, ()), policy, train, first)
                groups[v.heat, '28', 'slow30', layer, policy].append(sample)
    return groups


def block_median(rows, field):
    return median(s.row[field] for s in rows) if rows else None


def summarize(key, samples, policy):
    heat, scope, phase, layer, _ = key
    out = dict(heat=heat, scope=scope, phase=phase, layer=layer, policy=policy)
    reasons = []
    groups = {}
    for pair in ('AA', 'AB'):
        present = [s for s in samples if s.row['pair'] == pair]
        rows = groups[pair] = [s for s in present if s.row['valid' if policy == 'valid' else 'scoreable']]
        orders = Counter(s.row['order'] for s in rows)
        out[pair+'_n'] = len(rows)
        out[pair+'_blocks'] = keys(s.row['block'] for s in rows)
        out[pair+'_excluded'] = ' / '.join(s.row['block']+'='+s.row['reason']
                    for s in present if not s.row['valid' if policy == 'valid' else 'scoreable'])
        if len(rows) < 3:
            reasons.append(f'{pair}_{len(rows)}_of_3')
        for order in ORDERS:
            out[pair+'_'+order] = orders[order]
            if not orders[order]:
                reasons.append(f'{pair}_missing_{order}')
        out[pair+'_n_per_arm'] = sum(s.row['n_per_arm'] for s in rows)
        out[pair+'_coverage'] = (sum(s.row['n'] for s in rows)/sum(s.row['grid'] for s in rows)
                                  if rows else None)
        for arm in 'AB':
            name = pair+'_'+arm+'_'
            raw = [x for s in rows for x in s.frames[arm]]
            per_pass = [p['p99_ms'] for s in rows for p in s.passes if p['arm'] == arm]
            out[name+'ms'] = block_median(rows, arm+'_ms')
            out[name+'pooled_p95_ms'] = pct(raw, 95)
            out[name+'pooled_p99_ms'] = pct(raw)
            out[name+'median_pass_p99_ms'] = median(per_pass) if raw else None
            out[name+'worst_pass_p99_ms'] = max(per_pass) if raw else None
            out[name+'skip'] = sum(s.row[arm+'_skip'] for s in rows)
            out[name+'sum30_ms'] = block_median(rows, arm+'_sum30_ms') if phase == 'slow30' else None
        for field in ('gain_ms', 'gain_pct', 'p99_gain_ms'):
            out[pair+'_'+field] = block_median(rows, field)
        if phase == 'slow30':
            out[pair+'_gain30_ms'] = block_median(rows, 'gain30_ms')
            out[pair+'_first'] = keys(s.row['first'] for s in rows)
    aa, ab = groups['AA'], groups['AB']
    for field in ('gain_ms', 'p99_gain_ms', 'gain30_ms'):
        out['AA_max_abs_'+field] = max((abs(s.row[field]) for s in aa
                                        if s.row[field] is not None), default=None)
    out['AA_max_abs_holdout_minus_train30_ms'] = max(
        (abs(s.row['AA_holdout_minus_train30_ms']) for s in aa
         if 'AA_holdout_minus_train30_ms' in s.row), default=None)
    threshold = max(.5, .03*out['AB_A_ms'], out['AA_max_abs_gain_ms']) if aa and ab else None
    out['floor_ms'] = threshold
    out['floor30_ms'] = 30*threshold if phase == 'slow30' and threshold else None
    out['insufficient'] = keys(reasons)
    out['p99_lt100_per_arm'] = int(min(out['AA_n_per_arm'], out['AB_n_per_arm']) < 100)
    out['screen'] = 'descriptive' if policy == 'observed' else 'insufficient'
    if policy == 'valid' and not reasons:
        gains = [s.row['gain_ms'] for s in ab]
        out['screen'] = 'within_noise_or_mixed'
        if min(gains) > 0 and median(gains) > threshold:
            out['screen'] = 'mean_only_review'
        if max(gains) < 0 and -median(gains) > threshold:
            out['screen'] = 'mean_only_regression'
    return out


def analyze(blocks):
    require(len({b.key for b in blocks}) == len(blocks), 'duplicate block in analysis')
    tables = {name: [] for name in ('poses', 'passes', 'blocks', 'aa_windows', 'selection', 'summary')}
    groups = collect([View(b) for b in blocks], tables)
    for key, samples in groups.items():
        for s in samples:
            tables['blocks'].append(s.row)
            tables['passes'].extend(s.passes)
        for policy in (key[-1],) if key[-1] else FILTERS:
            tables['summary'].append(summarize(key, samples, policy))
    return tables


def fmt(x):
    if x is None:
        return '—'
    return f'{x:.3f}' if isinstance(x, float) else str(x)


def snapshot(info, tables):
    counts = Counter(rec['state'] for rec in info['runs'])
    lines = ['# FX16 · Build 217 Arc07 黄昏复算', '',
             f"采集目录快照 {info['snapshot_utc']}。纳入 {counts['included']} 块，缺 ok {counts['unfinished']} 块，"
             f"拒收 {counts['rejected']} 块，范围外 {counts['out_of_scope']} 项。详见 index.json。",
             '', '单位为离屏整帧 GPU ms。raw 保留全部帧，p0 仅保留同姿态四趟热级相同且均无 pending 的帧。'
             'p0 不能证明驻留相同。AA 的 A 和 B 仅表示槽位。收益取 A 减 B，正数表示右臂较快。'
             '两臂 P99 用各自原始帧，区块差取中位数。', '']
    if not counts['included']:
        lines.append('没有完整且通过输入核对的区块。AA 和 AB 均不足，无法估计噪声或比较。')
        return '\n'.join(lines)+'\n'
    lines += ['## 重点结果', '',
              '每行按热级、阶段及筛法分组。observed 保留漂移超限块，valid 才检查热级与漂移。'
              '均值只列 AB，AA 波动为区块内两臂平均帧时差的最大绝对值。'
              '独立计分的块数同时列出。少于三块或缺任一顺序均不下结论。', '',
              '| 热级 | 范围 | 分层 | 筛法 | AA / AB | AA 波动 | AA P99 左 / 右 | AB 均值 A / B | AB P99 A / B | 初筛 |',
              '|---|---|---|---|---|---|---|---|---|---|']
    for r in tables['summary']:
        if r['scope'] not in ('27', '20', '21', '28', 'city2', 'city3', 'city8', 'route11'):
            continue
        if r['phase'] not in ('measured', 'band40', 'slow30'):
            continue
        stats = [r['heat'], r['scope']+' '+r['phase'], r['layer'], r['policy'],
                 f"{r['AA_n']} / {r['AB_n']}", fmt(r['AA_max_abs_gain_ms']),
                 fmt(r['AA_A_pooled_p99_ms'])+' / '+fmt(r['AA_B_pooled_p99_ms']),
                 fmt(r['AB_A_ms'])+' / '+fmt(r['AB_B_ms']),
                 fmt(r['AB_A_pooled_p99_ms'])+' / '+fmt(r['AB_B_pooled_p99_ms']), r['screen']]
        lines.append('| '+' | '.join(str(x).replace('|', ',') for x in stats)+' |')
    lines += ['', '## 28 号独立选窗', '',
              '| 留出或对照 | 筛法 | 训练 AA | 起止姿态 | raw 合计 A / B | p0 留存 | p0 合计 A / B |',
              '|---|---|---|---|---|---|---|']
    selected = {(r['block'], r['policy'], r['layer']): r for r in tables['blocks'] if r['phase'] == 'slow30'}
    for d in tables['selection']:
        raw, p0 = [selected[d['block'], d['policy'], layer] for layer in LAYERS]
        span = d['reason'] if d['first'] is None else f"{d['first']}–{d['last']}"
        def total(row):
            if d['policy'] == 'valid' and not row['valid']:
                return '—'
            return fmt(row['A_sum30_ms'])+' / '+fmt(row['B_sum30_ms'])
        lines.append('| '+' | '.join([d['block'], d['policy'], d['train'].replace('|', ',') or '—',
                      span, total(raw), str(p0['n'])+'/30' if d['first'] is not None else '—', total(p0)])+' |')
    lines += ['', 'city2 为 20、21，city3 加 27，city8 再加 16–19、26。route11 包括山湖与跨音速。'
              '各段切入、稳态、含预滚和缺样原因见 summary.csv，逐块和逐趟核对见 blocks.csv、passes.csv。'
              'P99 与镜面跳过仅作风险提示。此表不证明等画质、真机性能、实际显示或任何发布条件。', '']
    return '\n'.join(lines)


def destination(label):
    require(re.fullmatch(r'[A-Za-z0-9_\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff-]{0,63}', label),
            'use a new label with letters, digits, Chinese characters, _ or -')
    require(Path(__file__).resolve().parent == HERE == HERE.resolve(), 'unexpected FX16 location')
    parent = HERE/'results'
    require(not parent.is_symlink(), 'linked results root')
    out = parent/label
    require(not out.exists() and not out.is_symlink(), 'label exists, choose a new --out')
    return out


def save(out, info, tables):
    out.mkdir(parents=True, exist_ok=False)
    for name, rows in tables.items():
        if not rows:
            continue
        fields = dict.fromkeys(k for row in rows for k in row)
        with (out/(name+'.csv')).open('x', encoding='utf-8', newline='') as fp:
            writer = csv.DictWriter(fp, fields)
            writer.writeheader()
            writer.writerows(rows)
    with (out/'snapshot.md').open('x', encoding='utf-8') as fp:
        fp.write(snapshot(info, tables))
    info.update(rows={k: len(v) for k, v in tables.items()}, scopes=SCOPES,
                scripts={n: sha((HERE/n).read_bytes()) for n in ('measure.py', 'evidence.py')},
                outputs={p.name: sha(p.read_bytes()) for p in sorted(out.iterdir()) if p.is_file()})
    # Last file is the completion marker. Never reuse a partial output.
    with (out/'index.json').open('x', encoding='utf-8') as fp:
        json.dump(info, fp, indent=2, ensure_ascii=False, allow_nan=False)
        fp.write('\n')


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out', required=True)
    args = cli.parse_args()
    try:
        out = destination(args.out)
        date = datetime.now(timezone.utc).isoformat()
        blocks, info = capture()
        info['snapshot_utc'] = date
        tables = analyze(blocks)
        save(out, info, tables)
    except (ValueError, OSError) as exc:
        cli.error(str(exc))
    print(out)
    print('Included:', keys(b.key for b in blocks) or 'none')
    for rec in info['runs']:
        if rec['state'] != 'included':
            print(rec['state'], rec['path'], rec['reason'])
    print('See snapshot.md and summary.csv. Timing only.')
    if any(r['state'] == 'rejected' for r in info['runs']):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
