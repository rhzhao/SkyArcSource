"""TILE04 offline analysis of Nora runs made with the TILE04 probe.

  python3 -B analyze.py OUT RUN_DIR [RUN_DIR ...] [--turn 3] [--bank 15] [--settle 15]

Each RUN_DIR is a nora.py output (raw.csv, run.json) that also holds
tile04_frames.csv, tile04_events.csv, tile04_static.csv and optionally the
SKYARC_STREAM211 stream.csv. OUT must not exist. Standard library only, light CPU.

Definitions (see report.md):
- need: tile passes the main-pass rule for fine terrain in this frame
  (visible(&clip,t) and |center-focus| < DETAIL). Nothing else counts.
- miss: needed but not resident, so drawn from the base survey (degraded).
- late: an episode (consecutive need frames of one tile) whose first frame is a
  miss. Stream::pending()/raw.csv pending is reported but never called late.
- predicted: the tile entered the plan only through the 1.15 s look-ahead
  point (reason 'a' without 'n').
- cold / turn / straight are reporting phases, never culling rules.
"""
from pathlib import Path
import argparse, csv, json, math, statistics, sys
from collections import defaultdict, Counter

WINDOWS = [('港铁', 6.18, 7.18), ('绿穹顶', 8.60, 9.60), ('湖心', 14.3, 15.3),
           ('东岸', 16.3, 17.3), ('越顶', 17.8, 18.8), ('离场', 18.8, 21.0)]
# CONTRACT "14/28 跨音速 i234..273", read as local frame index 234..273.
TRANSONIC = (234, 273)
HORIZON_FRAMES = 1.15 * 30
# route/nora.rs PHOTOS (local frames of 01-04). Pixel pairs are only comparable
# when the resident terrain set (active_hash) is equal in both runs.
PHOTOS = (150, 264, 429, 504)


def pct(xs, q):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    k = max(0, min(len(xs) - 1, math.ceil(q / 100 * len(xs)) - 1))
    return xs[k]


def stats(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return dict(n=0)
    return dict(n=len(xs), mean=round(statistics.fmean(xs), 3), p50=pct(xs, 50),
                p95=pct(xs, 95), p99=pct(xs, 99), max=max(xs))


def idset(s):
    return set(int(x) for x in s.split(';') if x != '') if s else set()


def wrap(d):
    return (d + 180) % 360 - 180


def window(t):
    for name, a, b in WINDOWS:
        if a <= t < b:
            return name
    return '其他'


def read_csv(path):
    with open(path, newline='') as f:
        return list(csv.DictReader(f))


def load(run, args):
    run = Path(run)
    need = ['raw.csv', 'tile04_frames.csv', 'tile04_events.csv', 'tile04_static.csv']
    for n in need:
        if not (run / n).is_file():
            raise SystemExit(f'{run}: missing {n} (was TILE04_OUT set with the patched exe?)')
    meta = json.loads((run / 'run.json').read_text()) if (run / 'run.json').is_file() else {}
    raw = read_csv(run / 'raw.csv')
    fr = read_csv(run / 'tile04_frames.csv')
    ev = read_csv(run / 'tile04_events.csv')
    st = read_csv(run / 'tile04_static.csv')
    stream = read_csv(run / 'stream.csv') if (run / 'stream.csv').is_file() else None
    checks = {}
    checks['rows_raw'] = len(raw)
    checks['rows_probe'] = len(fr)
    checks['rows_equal'] = len(raw) == len(fr)
    n = min(len(raw), len(fr))
    checks['seq_ok'] = all(int(fr[i]['frame_seq']) == i for i in range(n))
    checks['adv_equals_seq'] = sum(int(fr[i]['adv']) == i for i in range(n))
    dpos = [max(abs(float(fr[i][a]) - float(raw[i][b])) for a, b in (('px', 'x'), ('py', 'y'), ('pz', 'z')))
            for i in range(n)]
    checks['pos_max_diff_m'] = max(dpos) if dpos else None
    checks['period_match'] = all(fr[i]['period'] == raw[i]['period'] for i in range(n))
    checks['fine_drawn_match'] = all(fr[i]['fine'] == fr[i]['fine_drawn'] for i in range(n))
    checks['frames_expected'] = [int(r['frame']) for r in raw] == list(range(-60, 630))
    checks['probe_off_or_failed'] = int(fr[-1]['frame_seq']) + 1 != len(raw) if fr else True
    # ---- per frame
    rows = []
    for i in range(n):
        r, f = raw[i], fr[i]
        rows.append(dict(
            i=i, frame=int(r['frame']), t=float(r['t']), t_ms=float(f['t_ms']),
            adv=int(f['adv']), window=window(float(r['t'])),
            segment='preroll' if int(r['frame']) < 0 else 'measured',
            transonic=TRANSONIC[0] <= int(r['frame']) <= TRANSONIC[1],
            bank=float(r['bank']), speed=float(r['speed']), agl=float(r['agl']),
            gpu_ms=float(r['gpu_ms']), encode_ms=float(r['encode_ms']),
            pending=int(r['pending']), period=int(f['period']), direct=int(f['direct']),
            p=(float(f['px']), float(f['py']), float(f['pz'])),
            v=(float(f['vx']), float(f['vy']), float(f['vz'])),
            e=(float(f['ex']), float(f['ey']), float(f['ez'])),
            need=idset(f['need_ids']), miss=idset(f['miss_ids']), under=idset(f['bldg_miss_ids']),
            need_cov=float(f['need_cov']), miss_cov=float(f['miss_cov']),
            inflight=int(f['miss_inflight']), queued=int(f['miss_queued']), unplanned=int(f['miss_unplanned']),
            fol_need=int(f['fol_need']), fol_miss=int(f['fol_miss']),
            city_vis=int(f['city_vis']), city_drawn=int(f['city_drawn']), bldg_on_miss=int(f['bldg_on_miss']),
            wanted=int(f['wanted']), jobs=int(f['jobs']), active=int(f['active']),
            bytes=int(f['bytes']), limit=int(f['limit']), stream_pending=int(f['pending']),
            active_hash=f['active_hash'], probe_us=float(f['probe_us'])))
    # heading and camera yaw rates (deg/s), central difference at 30 Hz
    def yaw(dx, dz):
        return math.degrees(math.atan2(dx, dz))
    for k, row in enumerate(rows):
        a, b = rows[max(0, k - 1)], rows[min(n - 1, k + 1)]
        span = max(1, b['i'] - a['i']) / 30
        row['heading_rate'] = wrap(yaw(b['v'][0], b['v'][2]) - yaw(a['v'][0], a['v'][2])) / span
        ca = yaw(a['p'][0] - a['e'][0], a['p'][2] - a['e'][2])
        cb = yaw(b['p'][0] - b['e'][0], b['p'][2] - b['e'][2])
        row['camera_rate'] = wrap(cb - ca) / span
    cold_end = n
    for k in range(n):
        if all(not rows[j]['miss'] for j in range(k, min(n, k + args.settle))) and k + args.settle <= n:
            cold_end = k
            break
    for row in rows:
        if row['i'] < cold_end:
            row['phase'] = 'cold'
        elif (abs(row['heading_rate']) >= args.turn or abs(row['camera_rate']) >= args.turn
              or abs(row['bank']) >= args.bank):
            row['phase'] = 'turn'
        else:
            row['phase'] = 'straight'
    checks['cold_end_frame'] = rows[cold_end]['frame'] if cold_end < n else None
    # ---- events per tile, chronological (file order is lock order)
    per = defaultdict(list)
    for k, e in enumerate(ev):
        e = dict(k=k, adv=int(e['adv']), t=float(e['t_ms']), ev=e['event'], id=int(e['id']),
                 bytes=int(e['bytes']), us=float(e['dur_us']), info=e['info'])
        if e['ev'] != 'settle':
            per[e['id']].append(e)
    return dict(name=run.name, path=str(run), meta=meta, rows=rows, events=ev, per=per,
                static=st, stream=stream, checks=checks)


def state(evs, t):
    """Tile state from its events with time <= t."""
    s = dict(wanted=False, reason=None, want_t=None, want_adv=None, job=False, req_t=None,
             gen=False, rejected=None, queue_full=0, upload_t=None, upload_adv=None, resident=False)
    for e in evs:
        if e['t'] > t:
            break
        x = e['ev']
        if x == 'want_in':
            s.update(wanted=True, reason=e['info'].split(':')[0], want_t=e['t'], want_adv=e['adv'], queue_full=0)
        elif x == 'want_out':
            s['wanted'] = False
        elif x == 'request':
            s.update(job=True, req_t=e['t'], gen=False, rejected=None)
        elif x == 'gen_done':
            s['gen'] = True
        elif x == 'complete':
            s.update(job=False, gen=False)
        elif x == 'queue_full':
            s['queue_full'] += 1
        elif x == 'skip':
            s['rejected'] = e['info']
        elif x == 'upload':
            s.update(upload_t=e['t'], upload_adv=e['adv'], resident=True, rejected=None)
        elif x == 'evict':
            s['resident'] = False
    return s


def episodes(R):
    rows, per = R['rows'], R['per']
    out = []
    ids = set()
    for r in rows:
        ids |= r['need']
    for tid in sorted(ids):
        k = 0
        while k < len(rows):
            if tid not in rows[k]['need']:
                k += 1
                continue
            s = k
            while k < len(rows) and tid in rows[k]['need']:
                k += 1
            e = k - 1
            r0 = rows[s]
            st = state(per.get(tid, []), r0['t_ms'])
            late = tid in r0['miss']
            ready = None
            for j in range(s, e + 1):
                if tid not in rows[j]['miss']:
                    ready = j
                    break
            flicker = sum(1 for j in range((ready if ready is not None else e) + 1, e + 1)
                          if tid in rows[j]['miss'])
            if not late:
                cause = 'hit'
            elif st['job']:
                cause = 'inflight_generated' if st['gen'] else 'inflight_queue_or_gen'
            elif st['rejected']:
                cause = 'rejected_' + st['rejected']
            elif st['wanted']:
                cause = 'planned_not_requested'
            else:
                cause = 'unplanned'
            reason = st['reason'] or ''
            predicted = st['wanted'] and 'a' in reason and 'n' not in reason
            under = any(tid in rows[j]['under'] for j in range(s, (ready if ready is not None else e + 1)))
            lead_f = (r0['adv'] - st['want_adv']) if st['want_adv'] is not None else None
            out.append(dict(
                run=R['name'], id=tid, start=r0['frame'], end=rows[e]['frame'], frames=e - s + 1,
                window=r0['window'], segment=r0['segment'], phase=r0['phase'], transonic=r0['transonic'],
                late=int(late), censored=int(late and ready is None),
                wait_frames=(ready - s) if ready is not None else None,
                wait_ms=round(rows[ready]['t_ms'] - r0['t_ms'], 3) if ready is not None else None,
                censored_at_least_frames=(e - s + 1) if late and ready is None else None,
                flicker_frames=flicker, cause=cause, reason=reason, predicted=int(bool(predicted)),
                lead_frames=lead_f,
                lead_ms=round(r0['t_ms'] - st['want_t'], 3) if st['want_t'] is not None else None,
                ready_lead_frames=(r0['adv'] - st['upload_adv']) if (not late and st['upload_adv'] is not None) else None,
                late_vs_horizon=(round(lead_f - HORIZON_FRAMES, 1) if (predicted and lead_f is not None) else None),
                under_buildings=int(under), queue_full_seen=st['queue_full']))
    return out


def uploads(R):
    rows, per = R['rows'], R['per']
    adv_need = defaultdict(set)
    for r in rows:
        for tid in r['need']:
            adv_need[tid].add(r['adv'])
    last_adv = rows[-1]['adv'] if rows else 0
    out = []
    for tid, evs in per.items():
        req = gen = comp = None
        for k, e in enumerate(evs):
            x = e['ev']
            if x == 'request':
                req, gen, comp = e, None, None
            elif x == 'gen_done':
                gen = e
            elif x == 'complete':
                comp = e
            elif x in ('upload', 'upload_fail'):
                ev_end = next((f for f in evs[k + 1:] if f['ev'] == 'evict'), None)
                v = ev_end['adv'] if ev_end else last_adv + 1
                used = any(a in adv_need[tid] for a in range(e['adv'], v))
                gen_ms = gen['us'] / 1000 if gen else None
                out.append(dict(
                    run=R['name'], id=tid, upload_adv=e['adv'], ok=int(x == 'upload'),
                    charged=e['bytes'], resident=int(e['info']) if x == 'upload' and e['info'] else None,
                    upload_ms=round(e['us'] / 1000, 4),
                    request_adv=req['adv'] if req else None,
                    queue_ms=round(gen['t'] - gen['us'] / 1000 - req['t'], 3) if (req and gen) else None,
                    gen_ms=round(gen_ms, 3) if gen_ms is not None else None,
                    handoff_ms=round(comp['t'] - gen['t'], 3) if (comp and gen) else None,
                    request_to_upload_ms=round(e['t'] - req['t'], 3) if req else None,
                    request_to_upload_frames=(e['adv'] - req['adv']) if req else None,
                    evict_adv=ev_end['adv'] if ev_end else None,
                    needed_while_resident=int(used)))
                req = gen = comp = None
    return out


def frame_group(rows):
    need = sum(len(r['need']) for r in rows)
    miss = sum(len(r['miss']) for r in rows)
    direct = [r for r in rows if r['direct']]
    return dict(
        frames=len(rows),
        frames_with_miss=sum(1 for r in rows if r['miss']),
        need_tile_frames=need, miss_tile_frames=miss,
        ready_ratio=round(1 - miss / need, 5) if need else None,
        miss_inflight=sum(r['inflight'] for r in rows), miss_queued=sum(r['queued'] for r in rows),
        miss_unplanned=sum(r['unplanned'] for r in rows),
        miss_cov_sum=round(sum(r['miss_cov'] for r in rows), 4),
        miss_cov_max=round(max((r['miss_cov'] for r in rows), default=0), 4),
        need_cov_mean=round(statistics.fmean([r['need_cov'] for r in rows]), 4) if rows else None,
        foliage_miss_frames=sum(1 for r in direct if r['fol_miss']),
        city_drawn=stats([r['city_drawn'] for r in rows]),
        bldg_on_miss_frames=sum(1 for r in rows if r['bldg_on_miss']),
        pending_frames=sum(r['pending'] for r in rows),
        pending_without_miss=sum(1 for r in rows if r['pending'] and not r['miss']),
        miss_without_pending=sum(1 for r in rows if r['miss'] and not r['pending']),
        wall_ms_per_frame=stats([b['t_ms'] - a['t_ms'] for a, b in zip(rows, rows[1:])]),
        probe_us=stats([r['probe_us'] for r in rows]))


def episode_group(eps):
    late = [e for e in eps if e['late']]
    pred = [e for e in eps if e['predicted']]
    return dict(
        episodes=len(eps), hits=len(eps) - len(late), late=len(late),
        censored=sum(e['censored'] for e in eps),
        hit_rate=round(1 - len(late) / len(eps), 4) if eps else None,
        late_wait_frames=stats([e['wait_frames'] for e in late]),
        late_wait_ms=stats([e['wait_ms'] for e in late]),
        causes=dict(Counter(e['cause'] for e in late)),
        flicker_frames=sum(e['flicker_frames'] for e in eps),
        under_buildings_late=sum(1 for e in late if e['under_buildings']),
        predicted=dict(episodes=len(pred), late=sum(e['late'] for e in pred),
                       hit_rate=round(1 - sum(e['late'] for e in pred) / len(pred), 4) if pred else None,
                       lead_frames=stats([e['lead_frames'] for e in pred]),
                       late_wait_frames=stats([e['wait_frames'] for e in pred if e['late']]),
                       lead_minus_horizon=stats([e['late_vs_horizon'] for e in pred])))


def traffic(R, ups):
    per = Counter()
    by = defaultdict(lambda: Counter())
    cost = {}
    for e in R['events']:
        x, tid, b = e['event'], int(e['id']), int(e['bytes'])
        per[x] += 1
        if x == 'complete':
            cost[tid] = b
            by['complete_' + e['info']]['n'] += 1
            by['complete_' + e['info']]['bytes'] += b
            by['complete_' + e['info']]['gen_ms'] += float(e['dur_us']) / 1000
        if x == 'skip':
            by['skip_' + e['info']]['n'] += 1
            by['skip_' + e['info']]['bytes'] += b
    req = [int(e['id']) for e in R['events'] if e['event'] == 'request']
    unused = [u for u in ups if u['ok'] and not u['needed_while_resident']]
    ended = [u for u in unused if u['evict_adv'] is None]
    return dict(
        counts=dict(per), requests=len(req),
        request_bytes_known=sum(cost[i] for i in req if i in cost),
        requests_unknown_cost=sum(1 for i in req if i not in cost),
        uploads=sum(u['ok'] for u in ups),
        upload_charged_bytes=sum(u['charged'] for u in ups if u['ok']),
        upload_resident_bytes=sum(u['resident'] or 0 for u in ups if u['ok']),
        upload_failed=sum(1 for u in ups if not u['ok']),
        stale_dropped=dict(n=by['complete_stale']['n'], bytes=by['complete_stale']['bytes'],
                           gen_ms=round(by['complete_stale']['gen_ms'], 3)),
        skipped={k[5:]: dict(v) for k, v in by.items() if k.startswith('skip_')},
        wasted_evicted_unused=dict(n=len(unused) - len(ended),
                                   bytes=sum(u['charged'] for u in unused if u['evict_adv'] is not None)),
        resident_unused_at_end=dict(n=len(ended), bytes=sum(u['charged'] for u in ended)),
        queue_full=per['queue_full'],
        request_to_upload_ms=stats([u['request_to_upload_ms'] for u in ups]),
        request_to_upload_frames=stats([u['request_to_upload_frames'] for u in ups]),
        queue_ms=stats([u['queue_ms'] for u in ups]), gen_ms=stats([u['gen_ms'] for u in ups]),
        handoff_ms=stats([u['handoff_ms'] for u in ups]), upload_ms=stats([u['upload_ms'] for u in ups]))


def stream_cross(R, tr):
    s = R['stream']
    if not s:
        return None
    tot = lambda k: sum(int(float(r[k])) for r in s)
    return dict(rows=len(s), uploads=tot('uploads'), stale=tot('stale'), queue_full=tot('queue_full'),
                requested=tot('requested'), rejected=tot('rejected'), evicted=tot('evicted'),
                match_uploads=tot('uploads') == tr['uploads'],
                match_stale=tot('stale') == tr['stale_dropped']['n'],
                match_queue_full=tot('queue_full') == tr['queue_full'],
                match_requested=tot('requested') == tr['requests'])


def buildings(R, eps):
    st = R['static']
    city = [r for r in st if r['kind'] == 'city']
    terrain = [r for r in st if r['kind'] == 'terrain']
    late_under = Counter()
    frames_under = Counter()
    for r in R['rows']:
        for tid in r['under']:
            frames_under[tid] += 1
    for e in eps:
        if e['late'] and e['under_buildings']:
            late_under[e['id']] += 1
    by_win = {}
    for name, _, _ in WINDOWS + [('其他', 0, 0)]:
        rs = [r for r in R['rows'] if r['window'] == name]
        if rs:
            by_win[name] = dict(city_drawn=stats([r['city_drawn'] for r in rs]),
                                bldg_on_miss_frames=sum(1 for r in rs if r['bldg_on_miss']))
    return dict(city_tiles=len(city), city_pages=len({r['page'] for r in city}), terrain_tiles=len(terrain),
                residency='city pages are built in Scene::build and never streamed; '
                          'only the terrain under/around them can be degraded',
                terrain_missing_under_drawn_buildings=dict(sorted(frames_under.items())),
                late_episodes_under_buildings=dict(sorted(late_under.items())), windows=by_win)


def cross_runs(runs):
    out = []
    for a in range(len(runs)):
        for b in range(a + 1, len(runs)):
            A, B = runs[a], runs[b]
            n = min(len(A['rows']), len(B['rows']))
            same = 0
            jac = []
            for i in range(n):
                x, y = A['rows'][i]['miss'], B['rows'][i]['miss']
                same += x == y
                if x | y:
                    jac.append(len(x & y) / len(x | y))
            out.append(dict(a=A['name'], b=B['name'],
                            same_key=(A['meta'].get('spec', '').split(':')[:3] == B['meta'].get('spec', '').split(':')[:3]),
                            frames=n, identical_miss_frames=same,
                            miss_jaccard_mean=round(statistics.fmean(jac), 4) if jac else None,
                            same_active_hash_frames=sum(A['rows'][i]['active_hash'] == B['rows'][i]['active_hash']
                                                        for i in range(n))))
    return out


def write_csv(path, rows):
    if not rows:
        path.write_text('')
        return
    with open(path, 'x', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def md(summary):
    L = ['# TILE04 地块就绪离线分析', '',
         '口径：need＝主通道精细地形判定（可见且距焦点 < DETAIL）；miss＝need 但未驻留、以基础测绘降级绘制；'
         '迟到＝need 片段首帧即 miss。pending 只单列，不算迟到。覆盖为包围球屏占比估计（未去重叠和遮挡）。', '']
    for run in summary['runs']:
        c = run['checks']
        L += [f"## {run['name']}  `{run['spec']}`", '',
              f"- 对齐：行数 {c['rows_raw']}/{c['rows_probe']}，adv=seq {c['adv_equals_seq']} 帧，"
              f"位置最大差 {c['pos_max_diff_m']} m，时段一致 {c['period_match']}，冷启动结束帧 {c['cold_end_frame']}", '']
        L += ['| 分组 | 帧 | 有缺帧 | 就绪率 | 片段 | 迟到 | 截尾 | 迟到等待 P50/P95 帧 | 预测片段/迟到 | 楼下缺地块帧 |',
              '|---|---:|---:|---:|---:|---:|---:|---|---|---:|']
        for g, v in run['groups'].items():
            f, e = v['frames'], v['episodes']
            w = e['late_wait_frames']
            L.append(f"| {g} | {f['frames']} | {f['frames_with_miss']} | {f['ready_ratio']} | {e['episodes']} | "
                     f"{e['late']} | {e['censored']} | {w.get('p50')}/{w.get('p95')} | "
                     f"{e['predicted']['episodes']}/{e['predicted']['late']} | {f['bldg_on_miss_frames']} |")
        t = run['traffic']
        L += ['', f"- 请求 {t['requests']}，上传 {t['uploads']}（计费 {t['upload_charged_bytes']} B），"
                  f"过期丢弃 {t['stale_dropped']}，跳过 {t['skipped']}，队列满 {t['queue_full']}",
              f"- 浪费：上传后未用即逐出 {t['wasted_evicted_unused']}；结束时仍未用 {t['resident_unused_at_end']}",
              f"- 请求→上传 ms {t['request_to_upload_ms']}", '']
    if summary['cross']:
        L += ['## 多次运行对照', '', '| A | B | 同配置 | 帧 | miss 完全相同帧 | Jaccard | 驻留哈希相同帧 |', '|---|---|---|---:|---:|---:|---:|']
        for x in summary['cross']:
            L.append(f"| {x['a']} | {x['b']} | {x['same_key']} | {x['frames']} | {x['identical_miss_frames']} | "
                     f"{x['miss_jaccard_mean']} | {x['same_active_hash_frames']} |")
    return '\n'.join(L) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('out')
    ap.add_argument('runs', nargs='+')
    ap.add_argument('--turn', type=float, default=3.0, help='deg/s heading or camera yaw rate')
    ap.add_argument('--bank', type=float, default=15.0, help='deg bank')
    ap.add_argument('--settle', type=int, default=15, help='consecutive miss-free frames that end cold start')
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=False)
    runs = [load(r, args) for r in args.runs]
    summary = dict(params=vars(args), horizon_frames=HORIZON_FRAMES, runs=[], cross=cross_runs(runs))
    all_eps, all_ups, all_frames = [], [], []
    for R in runs:
        eps, ups = episodes(R), uploads(R)
        all_eps += eps
        all_ups += ups
        groups = {}
        sel = {'measured': lambda r: r['segment'] == 'measured', 'preroll': lambda r: r['segment'] == 'preroll',
               'cold': lambda r: r['phase'] == 'cold', 'turn': lambda r: r['phase'] == 'turn',
               'straight': lambda r: r['phase'] == 'straight', 'transonic': lambda r: r['transonic']}
        for name, _, _ in WINDOWS:
            sel[name] = (lambda nm: (lambda r: r['window'] == nm))(name)
        for g, fn in sel.items():
            rs = [r for r in R['rows'] if fn(r)]
            frames = {r['frame'] for r in rs}
            groups[g] = dict(frames=frame_group(rs), episodes=episode_group([e for e in eps if e['start'] in frames]))
        tr = traffic(R, ups)
        photos = {r['frame']: r['active_hash'] for r in R['rows'] if r['frame'] in PHOTOS}
        summary['runs'].append(dict(name=R['name'], spec=R['meta'].get('spec'), checks=R['checks'],
                                    photo_active_hash=photos,
                                    groups=groups, traffic=tr, stream_csv=stream_cross(R, tr),
                                    buildings=buildings(R, eps)))
        for r in R['rows']:
            all_frames.append({k: (';'.join(map(str, sorted(v))) if isinstance(v, set) else
                                   (','.join(map(str, v)) if isinstance(v, tuple) else v))
                               for k, v in r.items()} | {'run': R['name']})
    (out / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str))
    (out / 'summary.md').write_text(md(summary))
    write_csv(out / 'episodes.csv', all_eps)
    write_csv(out / 'uploads.csv', all_ups)
    write_csv(out / 'frames.csv', all_frames)
    print(f'wrote {out}')


if __name__ == '__main__':
    main()
