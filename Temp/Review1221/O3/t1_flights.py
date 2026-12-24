"""O3 复算第一步：从每趟的 flight.csv / nora.csv 直接算逐趟指标，不调用项目已有的任何统计脚本。
输出 flights.csv：一趟一行。只读输入，不碰设备。"""
import csv, json, sys, statistics as st
from pathlib import Path
from datetime import datetime
OUT = Path('/Volumes/SkyArcStorage/Temp/Review1221/O3')
D219 = Path('/Volumes/SkyArcStorage/Deliveries/DuoGPU219')
DG = Path('/Volumes/SkyArcStorage/Diagnostics/DuoGPU')
ZONES = dict(port=(6.18, 7.18), town=(7.37, 9.60), dome=(8.60, 9.60), lake=(14.30, 15.30), east=(16.30, 17.30), cut1=(1.0, 21.0), full=(0.0, 21.0))


def rows(p):
    with open(p, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def union(iv):
    tot, end = 0.0, None
    for a, b in sorted(iv):
        if end is None or a >= end:
            tot += b - a; end = b
        elif b > end:
            tot += b - end; end = b
    return tot


def pct(v, q):
    v = sorted(v); k = (len(v) - 1) * q; i = int(k)
    return v[i] + (v[min(i + 1, len(v) - 1)] - v[i]) * (k - i)


def one(data):
    f, n = rows(data / 'flight.csv'), rows(data / 'nora.csv')
    assert len(f) == len(n), data
    fr = [(float(a['t']), float(a['present_s']), float(a['gpu_start_s']), float(a['gpu_end_s']), int(b['uploads']), int(b['charged_bytes']), int(a['thermal']), int(b['battery_state'])) for a, b in zip(f, n)]
    out = dict(rows=len(fr), heats='|'.join(map(str, sorted({x[6] for x in fr}))), powers='|'.join(map(str, sorted({x[7] for x in fr}))), aircraft='|'.join(sorted({b['aircraft'] for b in n})), first_heat=fr[0][6], last_heat=fr[-1][6])
    for z, (lo, hi) in ZONES.items():
        s = [x for x in fr if lo <= x[0] < hi]
        p = [x[1] for x in s if x[1] > 0]
        d = [(b - a) * 1000 for a, b in zip(p, p[1:])]
        out[z + '_n'] = len(s)
        out[z + '_fps'] = (len(p) - 1) / (p[-1] - p[0]) if len(p) > 1 else ''
        out[z + '_gpu'] = st.median((x[3] - x[2]) * 1000 for x in s)
        # 逐帧 GPU 独占增量：去掉与上一条命令重叠的部分，约等于吞吐成本
        out[z + '_busy'] = union([(x[2], x[3]) for x in s]) * 1000 / len(s)
        out[z + '_uploads'] = sum(x[4] for x in s)
        out[z + '_bytes'] = sum(x[5] for x in s)
        if z in ('cut1', 'full', 'town') and d:
            out[z + '_p99'] = pct(d, .99); out[z + '_p95'] = pct(d, .95); out[z + '_max'] = max(d)
        if z in ('cut1', 'full'):
            w, j = [], 0
            for i in range(len(p)):  # (t, t+1s] 内的呈现帧
                if p[i] + 1.0 > p[-1]: break
                while j < len(p) and p[j] <= p[i] + 1.0: j += 1
                w.append(j - i - 1)
            out[z + '_worst'] = min(w)
    # 老城每 100 ms 分箱
    return out


def iso(s):
    return datetime.fromisoformat(s).timestamp()


def main():
    res = []
    idx = rows(D219 / 'runs.csv')
    order = {}
    for r in idx:
        order.setdefault(r['block'], []).append(r)
        d = D219 / 'timing/frames' / r['run']
        k = r['run'].split('-')[2]  # MMDDhhmmss
        start = datetime(2026, 12, 20, int(k[4:6]), int(k[6:8]), int(k[8:10])).timestamp()
        res.append(dict(batch='B' + r['build'], block=r['block'], build=r['build'], stage=r['stage'], p=int(r['p']), q=int(r['q']), order=r['order'], slot=int(r['slot']), arm=r['arm'], cand=r['candidate'], start=start, report_valid=r['valid_flight'], drift=r['drift'], run=r['run'], **one(d)))
    def add(batch, block, build, root, name, slot, arm, period, start):
        res.append(dict(batch=batch, block=block, build=build, stage='', p=period, q=1, order='', slot=slot, arm=arm, cand='', start=start, report_valid='', drift='', run=name, **one(root / name / 'data')))
    R7 = DG / '227/OldTown/runs'
    for r in rows('/Volumes/SkyArcStorage/Deliveries/DuoGPU227/identity.csv'):
        n = r['name']; add('B225-227', 'r3', '225', R7, n, int(n[3]), n[-1], 0, iso(r['launch']))
    R8 = DG / '228/F406/runs'
    for d in sorted(R8.iterdir()):
        if d.name.split('-')[0] in ('four1', 'five1', 'five2', 'five3', 'five4', 'six1', 'six2'):
            b, s, a = d.name.split('-')
            rec = json.load(open(d / 'spec.json'))
            t = None
            for key in ('start', 'launch', 'launched', 'at'):
                if isinstance(rec, dict) and key in rec: t = rec[key]
            add({'four1': 'B228', 'six1': 'B230', 'six2': 'B230'}.get(b, 'B229'), b, '', R8, d.name, int(s), a, 0, iso(t) if isinstance(t, str) else '')
    R1 = DG / '231/Arc07/runs'
    led = {x['name']: x for x in rows('/Volumes/SkyArcStorage/Deliveries/DuoGPU231/evidence/ledger.csv')}
    for i, n in enumerate(['01-f', '02-f', '03-facade-color', '04-half-blocks', '05-wall-constant', '06-facade-no-rt', '07-no-planar', '08-color-half', '09-f'], 1):
        add('B231', 'abl', '231', R1, n, i, 'F' if n.endswith('-f') else n[3:], 0, iso(led[n]['start']))
    keys = []
    for r in res:
        for k in r:
            if k not in keys: keys.append(k)
    with open(OUT / 'flights.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, keys); w.writeheader(); w.writerows(res)
    print(len(res), 'flights')


main()
