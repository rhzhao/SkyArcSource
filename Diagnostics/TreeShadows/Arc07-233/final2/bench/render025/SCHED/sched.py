#!/usr/bin/env python3
"""SCHED · 03 调度诊断（只读、离线、仅 CPU）。

输入：历史 Build 210 iPhone Duo 设备记录 Diagnostics/Economy210/duo1219/{timing,stages}
（2026-12-19 已采集，不重新上设备）。不会修改输入。
输出：OUT 目录下的 CSV 与 summary.txt。

  python3 -I -B sched.py [SRC] [OUT]

口径
- 上屏间隔：相邻两个 present_s>0 的帧时间差。present_s<=0 计为“缺戳”，单独统计，不会插值。
- 进场分段（从切入算起）：以每段第一个有效 present 为 0 点，间隔按“结束帧”的时刻归段（entry_after_cut 只含段间切入；run_start_warmup 为每次运行首段，含 t<0 预热，单列）：
  0–0.2 s、0.2–0.5 s、≥0.5 s 为稳态。另给 t>=0（官方计时起点）口径以便对照。
- 跨界：上一段最后一帧 → 下一段第一帧的间隔。官方 duo-results.py 排除此项，这里另列，
  并在“全程连续”口径中计入（含首段 t<0 预热）。
- 最慢秒：沿用官方定义，即任一 (t, t+1] 窗口内的最少上屏帧数，并另报其所在位置。
- 等待：cpu_ms≈encode_ms+drawable_ms+余量（实测余量中位约 0.14 ms），因此 drawable_ms 视为
  CPU 等待 drawable。GPU 空闲 = 下一帧 gpu_start − 本帧 gpu_end（负值表示两帧重叠在途）。
  上屏滞后 = present − gpu_end。
- 空等：GPU 空闲 >0 的帧间隙；慢帧（间隔 >33.5 ms）按主因归类。
- 重复提交：同段相邻帧仿真时间 t 相同；或 gpu_start、present_s（非零）重复；以及 stages 计数里
  同一帧、同一 pass 重复出现。帧内 pass 顺序空隙由 stages.csv 的起止时间推得。
"""
import collections, csv, math, statistics as st, sys
from pathlib import Path

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else '/Volumes/SkyArcStorage/Diagnostics/Economy210/duo1219')
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else '/Volumes/SkyArcStorage/Diagnostics/Materials211/jobs/SCHED/out')
SLOW = 33.5
SEGS = ((0.0, 0.2, '0-0.2'), (0.2, 0.5, '0.2-0.5'), (0.5, math.inf, 'steady'))


def pct(v, p):  # 与 duo-results.py 相同的 nearest-rank 定义
    v = sorted(v)
    return v[math.ceil(p * len(v)) - 1] if v else ''


def stats(g):
    if not g:
        return dict(n=0, p50='', p95='', p99='', max='', over33=0)
    return dict(n=len(g), p50=round(pct(g, .5), 3), p95=round(pct(g, .95), 3), p99=round(pct(g, .99), 3),
                max=round(max(g), 3), over33=sum(x > SLOW for x in g))


def worst_second(times):
    """官方口径：(t,t+1] 最少帧数及起点。"""
    best, at, j = math.inf, None, 0
    for i, t in enumerate(times):
        if t + 1 > times[-1]:
            break
        while j < len(times) and times[j] <= t + 1:
            j += 1
        if j - i - 1 < best:
            best, at = j - i - 1, t
    return best, at


def load(run_dir):
    f = next(run_dir.glob('*/data/flight.csv'))
    with f.open(encoding='utf-8') as h:
        rows = list(csv.DictReader(h))
    for r in rows:
        for k in ('t', 'cpu_ms', 'encode_ms', 'drawable_ms', 'present_s', 'gpu_start_s', 'gpu_end_s', 'thermal', 'skips'):
            r[k] = float(r[k])
    return f, rows


def write(name, rows):
    if not rows:
        return
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with (OUT / name).open('w', newline='', encoding='utf-8') as h:
        w = csv.DictWriter(h, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    seg_rows, run_rows, wait_rows, cut_rows, slow_rows, check_rows, stage_rows = [], [], [], [], [], [], []
    log = []
    for run_dir in sorted((SRC / 'timing').iterdir()):
        arm = run_dir.name
        f, rows = load(run_dir)
        settings = {(r['quality'], r['rt'], r['fx'], r['w'], r['h'], r['out_w'], r['out_h'], r['low_power'], r['interrupted'], r['weather'], r['status']) for r in rows}
        assert len(settings) == 1, (arm, settings)
        legs = collections.OrderedDict()
        for r in rows:
            legs.setdefault(r['id'], []).append(r)
        # ---- 缺戳与重复 ----
        miss = [r for r in rows if r['present_s'] <= 0]
        nz = [r['present_s'] for r in rows if r['present_s'] > 0]
        dup_present = len(nz) - len(set(nz))
        dup_gpu = len(rows) - len({r['gpu_start_s'] for r in rows})
        dup_t = sum(1 for a, b in zip(rows, rows[1:]) if a['id'] == b['id'] and a['t'] == b['t'])
        order_bad = sum(1 for a, b in zip(nz, nz[1:]) if b <= a)
        bad_gpu = sum(1 for r in rows if not (r['gpu_end_s'] > r['gpu_start_s'] > 0))
        # ---- 段内与进场分段 ----
        legs_g = {}
        cut_basis = collections.defaultdict(list)
        t0_basis = collections.defaultdict(list)
        entry_basis = collections.defaultdict(list)   # 段间切入：排除每次运行首段（含 t<0 预热）
        start_basis = collections.defaultdict(list)   # 运行首段：从首个有效 present 起
        first_leg = next(iter(legs))
        within_t0 = []
        for lid, g in legs.items():
            pres = [r for r in g if r['present_s'] > 0]
            t_first = pres[0]['present_s']
            legs_g[lid] = pres
            for a, b in zip(pres, pres[1:]):
                gap = 1000 * (b['present_s'] - a['present_s'])
                el = b['present_s'] - t_first
                seg = next(s for lo, hi, s in SEGS if lo <= el < hi)
                cut_basis[seg].append(gap)
                (start_basis if lid == first_leg else entry_basis)[seg].append(gap)
                if a['t'] >= 0:
                    within_t0.append(gap)
            tp = [r for r in pres if r['t'] >= 0]
            for a, b in zip(tp, tp[1:]):
                el = b['present_s'] - tp[0]['present_s']
                seg = next(s for lo, hi, s in SEGS if lo <= el < hi)
                t0_basis[seg].append(1000 * (b['present_s'] - a['present_s']))
            # 每段的进场分段
            per = collections.defaultdict(list)
            for a, b in zip(pres, pres[1:]):
                el = b['present_s'] - t_first
                per[next(s for lo, hi, s in SEGS if lo <= el < hi)].append(1000 * (b['present_s'] - a['present_s']))
            for _, _, s in SEGS:
                seg_rows.append(dict(arm=arm, leg=lid, scene=g[0]['scene'], segment=s, **stats(per[s])))
        # ---- 跨界 ----
        ids = list(legs_g)
        cuts = []
        for a, b in zip(ids, ids[1:]):
            gap = 1000 * (legs_g[b][0]['present_s'] - legs_g[a][-1]['present_s'])
            cuts.append(gap)
            cut_rows.append(dict(arm=arm, from_leg=a, to_leg=b, gap_ms=round(gap, 3),
                                 to_first_cpu_ms=legs[b][0]['cpu_ms'], to_first_encode_ms=legs[b][0]['encode_ms'],
                                 to_first_gpu_ms=round(1000 * (legs[b][0]['gpu_end_s'] - legs[b][0]['gpu_start_s']), 3)))
        # ---- 全程连续（含跨界、含 t<0 预热）----
        allp = sorted(nz)
        whole = [1000 * (b - a) for a, b in zip(allp, allp[1:])]
        w1, w1at = worst_second(allp)
        w1leg = next((r['id'] for r in rows if r['present_s'] >= w1at), '') if w1at else ''
        # 段内 t>=0 最慢秒（官方口径）
        lows = []
        for lid, pres in legs_g.items():
            tt = [r['present_s'] for r in pres if r['t'] >= 0]
            if len(tt) > 1 and tt[-1] - tt[0] >= 1:
                lows.append((worst_second(tt)[0], lid))
        wmin = min(lows) if lows else ('', '')
        heat = '/'.join(sorted({str(int(r['thermal'])) for r in rows}))
        base = dict(arm=arm, frames=len(rows), legs=len(legs), heat=heat, missing_present=len(miss),
                    missing_present_t_ge0=sum(r['t'] >= 0 for r in miss),
                    missing_at=';'.join(sorted({f"{r['id']}@t={r['t']:.2f}" for r in miss})))
        for label, g in (('within_t>=0(official)', within_t0), ('whole_incl_cuts_warmup', whole), ('cuts_only', cuts)):
            run_rows.append(dict(**base, basis=label, **stats(g)))
        run_rows[-2].update(worst_1s_frames=w1, worst_1s_leg=w1leg)
        run_rows[-3].update(worst_1s_frames=wmin[0], worst_1s_leg=wmin[1])
        for basis, d in (('entry_after_cut', entry_basis), ('run_start_warmup', start_basis), ('from_cut_all', cut_basis), ('from_t0', t0_basis)):
            for _, _, s in SEGS:
                seg_rows.append(dict(arm=arm, leg='ALL', scene='全航线', segment=f'{basis}:{s}', **stats(d[s])))
        # ---- 等待分析 ----
        frame = []
        for lid, g in legs.items():
            for i, r in enumerate(g):
                nxt = g[i + 1] if i + 1 < len(g) else None
                gpu = 1000 * (r['gpu_end_s'] - r['gpu_start_s'])
                idle = 1000 * (nxt['gpu_start_s'] - r['gpu_end_s']) if nxt else None
                lag = 1000 * (r['present_s'] - r['gpu_end_s']) if r['present_s'] > 0 else None
                gap = 1000 * (nxt['present_s'] - r['present_s']) if nxt and nxt['present_s'] > 0 and r['present_s'] > 0 else None
                el = r['present_s'] - legs_g[lid][0]['present_s'] if r['present_s'] > 0 else -1
                seg = next((s for lo, hi, s in SEGS if lo <= el < hi), 'nostamp')
                frame.append(dict(leg=lid, t=r['t'], seg=seg, cpu=r['cpu_ms'], enc=r['encode_ms'], draw=r['drawable_ms'],
                                  gpu=gpu, idle=idle, lag=lag, gap=gap, nxt_draw=nxt['drawable_ms'] if nxt else None,
                                  nxt_gpu=1000 * (nxt['gpu_end_s'] - nxt['gpu_start_s']) if nxt else None, nxt_enc=nxt['encode_ms'] if nxt else None))
        for seg in ('0-0.2', '0.2-0.5', 'steady', 'ALL'):
            fs = [x for x in frame if seg == 'ALL' or x['seg'] == seg]
            if not fs:
                continue
            idl = [x['idle'] for x in fs if x['idle'] is not None]
            row = dict(arm=arm, segment=seg, frames=len(fs))
            for k in ('cpu', 'enc', 'draw', 'gpu', 'lag'):
                v = [x[k] for x in fs if x[k] is not None]
                row[f'{k}_p50'] = round(pct(v, .5), 3)
                row[f'{k}_p95'] = round(pct(v, .95), 3)
            row.update(idle_p50=round(pct(idl, .5), 3), idle_p95=round(pct(idl, .95), 3),
                       idle_pos_frames=sum(x > 0 for x in idl), idle_pos_ms_total=round(sum(x for x in idl if x > 0), 1),
                       idle_gt4ms=sum(x > 4.17 for x in idl), overlap_frames=sum(x < 0 for x in idl))
            wait_rows.append(row)
        # 慢帧归因：间隔 a→b 超 33.5 ms，看 b 帧（导致迟到的那一帧）
        cause = collections.Counter()
        for x in frame:
            if x['gap'] is None or x['gap'] <= SLOW:
                continue
            if x['nxt_enc'] is not None and x['nxt_enc'] > 0.5 * x['gap']:
                c = 'cpu_encode'
            elif x['nxt_draw'] is not None and x['nxt_draw'] > 0.5 * x['gap']:
                c = 'drawable_wait(GPU/显示背压)'
            elif x['idle'] is not None and x['idle'] > 4.17:
                c = 'gpu_idle_bubble(空等)'
            elif x['nxt_gpu'] is not None and x['nxt_gpu'] > SLOW:
                c = 'gpu_long'
            else:
                c = 'other/pipelined'
            cause[(x['seg'], c)] += 1
            slow_rows.append(dict(arm=arm, leg=x['leg'], t=round(x['t'], 4), segment=x['seg'], gap_ms=round(x['gap'], 3),
                                  next_cpu=x['nxt_enc'], next_draw=x['nxt_draw'],
                                  next_gpu=round(x['nxt_gpu'], 3) if x['nxt_gpu'] is not None else '',
                                  idle_before=round(x['idle'], 3) if x['idle'] is not None else '', cause=c))
        check_rows.append(dict(arm=arm, source=str(f), rows=len(rows), missing_present=len(miss), dup_present_nonzero=dup_present,
                               dup_gpu_start=dup_gpu, dup_sim_t=dup_t, present_out_of_order=order_bad, bad_gpu=bad_gpu,
                               skips=int(sum(r['skips'] for r in rows)),
                               slow_causes=';'.join(f'{s}:{c}={n}' for (s, c), n in sorted(cause.items()))))
        # ---- 与官方 results.csv 交叉核对 ----
        off = next(run_dir.glob('*/data/results.csv'), None)
        if off:
            with off.open(encoding='utf-8') as h:
                o = next(r for r in csv.DictReader(h) if r['id'] == 'all')
            me = stats(within_t0)
            log.append(f"{arm}: official p95/p99/longest={o['p95']}/{o['p99']}/{o['longest']} worst_1s={o['worst_1s']}  "
                       f"recomputed={me['p95']}/{me['p99']}/{me['max']} worst_1s={wmin[0]}")
    # ---- stages：帧内 pass 重复与空隙 ----
    for run_dir in sorted((SRC / 'stages').iterdir()):
        f = next(run_dir.glob('*/data/stages.csv'))
        with f.open(encoding='utf-8') as h:
            st_rows = list(csv.DictReader(h))
        frames = collections.defaultdict(list)
        for r in st_rows:
            frames[(r['id'], r['repeat'])].append(r)
        dup = sum(1 for g in frames.values() if len({r['stage'] for r in g}) != len(g))
        gaps_f, gaps_v, serial = [], [], collections.Counter()
        for g in frames.values():
            for kind, out in (('f', gaps_f), ('v', gaps_v)):
                iv = sorted((float(r[f'{kind}_start_ms']), float(r[f'{kind}_start_ms']) + float(r[f'{kind}_ms']), r['stage']) for r in g)
                end, tot = iv[0][1], 0.0
                for s, e, _ in iv[1:]:
                    if s > end:
                        tot += s - end
                    end = max(end, e)
                out.append(tot)
            fo = [r['stage'] for r in sorted(g, key=lambda r: float(r['f_start_ms']))]
            serial[' > '.join(fo)] += 1
        stage_rows.append(dict(arm=run_dir.name, frames=len(frames), dup_pass_frames=dup,
                               frag_gap_ms_p50=round(pct(gaps_f, .5), 4), frag_gap_ms_max=round(max(gaps_f), 4),
                               vert_gap_ms_p50=round(pct(gaps_v, .5), 4), vert_gap_ms_max=round(max(gaps_v), 4),
                               top_order=serial.most_common(1)[0][0], order_variants=len(serial)))
    write('runs.csv', run_rows); write('segments.csv', seg_rows); write('waits.csv', wait_rows)
    write('cuts.csv', cut_rows); write('slow_frames.csv', slow_rows); write('checks.csv', check_rows)
    write('stage_gaps.csv', stage_rows)
    summary = ['# SCHED summary · Build 210 历史设备记录（不代表 211 候选）'] + log
    for r in run_rows:
        summary.append(f"{r['arm']} {r['basis']}: n={r['n']} p50={r['p50']} p95={r['p95']} p99={r['p99']} max={r['max']} "
                       f">33.5={r['over33']} worst1s={r.get('worst_1s_frames','')}@{r.get('worst_1s_leg','')} heat={r['heat']} missing={r['missing_present']}({r['missing_at']})")
    for r in seg_rows:
        if r['leg'] == 'ALL':
            summary.append(f"{r['arm']} {r['segment']}: n={r['n']} p50={r['p50']} p95={r['p95']} p99={r['p99']} max={r['max']} >33.5={r['over33']}")
    for r in check_rows:
        summary.append(f"{r['arm']} checks: miss={r['missing_present']} dupP={r['dup_present_nonzero']} dupGPU={r['dup_gpu_start']} dupT={r['dup_sim_t']} order={r['present_out_of_order']} badGPU={r['bad_gpu']} skips={r['skips']} | {r['slow_causes']}")
    for r in wait_rows:
        summary.append(f"{r['arm']} wait {r['segment']}: gpu50/95={r['gpu_p50']}/{r['gpu_p95']} draw50/95={r['draw_p50']}/{r['draw_p95']} "
                       f"enc95={r['enc_p95']} idle50/95={r['idle_p50']}/{r['idle_p95']} idle>0={r['idle_pos_frames']}/{r['frames']} ({r['idle_pos_ms_total']} ms) idle>4.17={r['idle_gt4ms']} lag50={r['lag_p50']}")
    for r in stage_rows:
        summary.append(f"stages {r['arm']}: frames={r['frames']} dup_pass={r['dup_pass_frames']} frag_gap p50/max={r['frag_gap_ms_p50']}/{r['frag_gap_ms_max']} vert_gap p50/max={r['vert_gap_ms_p50']}/{r['vert_gap_ms_max']} orders={r['order_variants']}")
    (OUT / 'summary.txt').write_text('\n'.join(summary) + '\n', encoding='utf-8')
    print('\n'.join(summary))


if __name__ == '__main__':
    main()
