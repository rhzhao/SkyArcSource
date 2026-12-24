#!/usr/bin/env python3
"""FX20 · Reduce saved Build 217 shock rows offline. No collector imports."""
import argparse
import csv
import hashlib
import io
import json
import math
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from metrics import SEC, MS, GROUPS, blocks, check, reduce_run

HOME = Path(__file__).resolve().parent
PHONE = HOME.parents[1] / 'phone217'
ENGINE = Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine')
K = ENGINE / 'bench/render030'
BASE = [
    ('shock-217-20261219-141835-ae7625', 1, '34b27073a698ee907e2041f97a1bddf660d52385de0038b0e107c8c3f55c647f'),
    ('shock-217-20261219-142153-c52ec2', 0, 'f5e1bc93e9b7cb5bfd162becfeee48fae86053a44a1d5f2153eb9a4ead135f0c'),
]
# Pin the reviewed collector plan and identity checks without running them.
GUARDS = {
    K / 'duo_shock.py': '863deadfaed95c16877a6969ccdf3100eddaa8426c5a9780f673768f5dba9561',
    K / 'duo217.py': '9cf016b98c4437eee66c21b624eb6034add035cffaf367a6e8b75a79829aa449',
    ENGINE / 'platform/Apple/install-duo.py': '1bec4c20117b66e4a0c48a71f9ef591a0accdb8d6ab7eea512dc2b5b6714a850',
}
PLAN = [(p, 'normal' if side == 'A' else diag)
        for p, diag, order in GROUPS for side in order]
SCHEMA = ('id period scene city t x y z speed mach bank yaw pitch cpu_ms hud_ms encode_ms '
          'drawable_ms thermal low_power allocated_bytes streaming skips quality rt fx w h '
          'out_w out_h present_s gpu_start_s gpu_end_s status interrupted mist_test full_mirror weather').split()
LEDGER = 'slot period mode folder started ended'.split()
MODES = {'normal': 0, 'direct': 1, 'clear': 2}
SOUND = math.sqrt(1.4 * 287.05 * (288.15 - 0.0065 * 690))
ZONE = ZoneInfo('America/Los_Angeles')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def obj(raw):
    def unique(pairs):
        check(len(pairs) == len(dict(pairs)), 'duplicate JSON key')
        return dict(pairs)
    return json.loads(raw, object_pairs_hook=unique)


def table(raw, fields):
    check(raw.endswith(b'\n'), 'incomplete CSV line')
    it = csv.reader(io.StringIO(raw.decode('utf-8')), strict=True)
    check(next(it, None) == fields, 'CSV schema / duplicate column')
    rows = []
    for n, values in enumerate(it, 2):
        check(len(values) == len(fields) and all(values), f'CSV row {n}: width or empty field')
        rows.append(dict(zip(fields, values)))
    return rows


def readback(before, after):
    ids = []
    for blob, build, version in ((before, '216', '0.10.29'), (after, '217', '0.10.30')):
        j = obj(blob)
        r = j['result']
        check(j['info']['outcome'] == 'success' and len(r['apps']) == 1, 'app readback')
        a = r['apps'][0]
        check((a['bundleIdentifier'], a['bundleVersion'], a['version']) ==
              ('org.skyarc.flightlab', build, version), 'bundle/build')
        ids.append(r['deviceIdentifier'])
    check(ids[0] and ids[0] == ids[1], 'device mismatch')


def sequence(raw):
    """Accept an exact contiguous prefix only. Never infer order from directory names."""
    rows = table(raw, LEDGER)
    check(len(rows) <= len(PLAN), 'too many slots')
    names = {name for name, _, _ in BASE}
    last = None
    for i, r in enumerate(rows):
        period, mode = PLAN[i]
        check((r['slot'], r['period'], r['mode']) == (str(i), str(period), mode),
              f'slot {i}: order/period/mode')
        folder = r['folder']
        m = re.fullmatch(r'shock-217-(\d{8}-\d{6})-[0-9a-f]{6}', folder)
        check(m and folder not in names, f'slot {i}: folder/duplicate')
        names.add(folder)
        stamp = datetime.strptime(m[1], '%Y%m%d-%H%M%S').replace(tzinfo=ZONE).timestamp()
        start, end = float(r['started']), float(r['ended'])
        check(math.isfinite(start) and math.isfinite(end) and 0 < start < stamp+1
              and stamp < end and end-start >= 14, f'slot {i}: timestamps')
        if last is not None:
            check(start-last >= (132 if i % 4 == 0 else 75) - .01, f'slot {i}: rest/order')
        last = end
    return rows


def manifest(raw, name, period, mode):
    expected = dict(build=217, mode='shock', ids=[str(14*(1+period))], run=name,
                    mist_test=None if mode == 'normal' else mode, full_mirror=False, weather=0)
    check(json.dumps(obj(raw), sort_keys=True) == json.dumps(expected, sort_keys=True),
          'run.json identity/build/config')


def launch(raw, name, period, count):
    lines = raw.decode().splitlines()
    required = {
        'Launched application': 'Launched application with org.skyarc.flightlab bundle identifier.',
        'Duo start': f'Duo start mode=shock run={name} legs=1',
        'SkyArc Apple': 'SkyArc Apple • native Metal • Apple A20 Pro GPU',
        'SkyArc selected aircraft': 'SkyArc selected aircraft=Arc07',
        'Metal [': 'Metal [1536, 1081] → [2853, 2007] MetalFX available=true',
        'SkyArc A1 Metal': 'SkyArc A1 Metal hardware RT • 5038538 triangles',
        'Duo aircraft': 'Duo aircraft=Arc07',
        'Duo done': f'Duo done rows={count} interrupted=false',
    }
    for prefix, wanted in required.items():
        check([s for s in lines if s.startswith(prefix)] == [wanted], 'launch: '+prefix)
    check([s for s in lines if re.match(r'Duo \d', s)] ==
          [f'Duo {14*(1+period)} 跨音速加速 period={period} thermal=-1'], 'launch: leg')
    check(lines.index(required['Duo start']) < lines.index(required['Duo aircraft']) <
          lines.index(required['Duo done']) and not any('Duo save error' in s for s in lines),
          'launch incomplete')


def pose_ok(r):
    # route::fly uses nearest 120 Hz pose. Mach uses unquantized route::at.
    t = r['t']
    a = max(0, min(10, t-1))
    if abs(r['mach'] - (200+20*a)/SOUND) > .000052:
        return False
    for tick in {round(120*(t+d)) for d in (-.000006, .000006)}:
        q = tick/120
        a = max(0, min(10, q-1))
        z = 1390 - 200*q - 10*a*a - 200*max(0, q-11)
        if abs(r['z']-z) < .002 and abs(r['speed']-200-20*a) < .001:
            return True
    return False


def flight(raw, period, mode):
    rows = table(raw, SCHEMA)
    constants = dict(id=14*(1+period), period=period, city=0, x=1850, y=690, bank=0,
                     yaw=4, pitch=-16, low_power=0, quality=1, rt=1, fx=1, w=1536, h=1081,
                     out_w=2853, out_h=2007, status=4, interrupted=0, mist_test=MODES[mode],
                     full_mirror=0, weather=0)
    prev, last_p = None, 0
    for n, r in enumerate(rows, 2):
        where = f'flight.csv:{n} '
        check(r.pop('scene') == '跨音速加速', where+'scene')
        for k, value in r.items():
            check(re.fullmatch(r'-?\d+(?:\.\d+)?', value) and math.isfinite(float(value)),
                  where+k+' numeric')
            r[k] = float(value)
        for k, expected in constants.items():
            check(r[k] == expected, where+k+' config')
        for k in ('thermal', 'streaming', 'skips', 'allocated_bytes'):
            check(r[k].is_integer() and r[k] >= 0, where+k)
            r[k] = int(r[k])
        check(r['thermal'] <= 3 and r['streaming'] <= 1 and r['allocated_bytes'] > 0,
              where+'thermal/streaming/allocation')
        check(-2 <= r['t'] < 12 and pose_ok(r), where+'route')
        check(r['cpu_ms'] > 0 and r['encode_ms'] > 0 and r['drawable_ms'] >= 0 and r['hud_ms'] >= 0
              and r['cpu_ms']+.003 >= r['drawable_ms']+r['encode_ms']+r['hud_ms'], where+'CPU')
        r['p'], r['a'], r['b'], r['u'] = (round(r[k]*SEC) for k in
                                            ('present_s', 'gpu_start_s', 'gpu_end_s', 't'))
        p, a, b = r['p'], r['a'], r['b']
        check(0 < a < b, where+'GPU timestamp')
        if p <= 0:
            check(r['t'] < 0 and p in (-SEC, 0), where+'missing present')
        else:
            check(p > last_p and p >= b, where+'present order / GPU end')
            last_p = p
        if prev:
            check(r['t'] > prev['t'] and a > prev['a'] and b > prev['b'], where+'clock order')
            check(r['u']-prev['u'] >= (prev['cpu_ms']-.013)*MS, where+'CPU order')
        prev = r
    check(rows and rows[0]['t'] == -2 and rows[-1]['t'] >= 11.75, 'truncated route')
    timed = [r for r in rows if r['t'] >= 0]
    check(timed[0]['t'] < .25 and timed[-1]['p']-timed[0]['p'] >= 11.5*SEC,
          'formal coverage')
    return rows


def collect(baseline_only):
    hashes = {}

    def read(path):
        raw = path.read_bytes()
        hashes[str(path)] = sha(raw)
        return raw

    for script, digest in GUARDS.items():
        check(sha(read(script)) == digest, script.name+' changed, review plan or device guard')
    install = read(PHONE/'install.log').decode().splitlines()
    check('已识别 iPhone Duo 真机。' in install and
          'org.skyarc.flightlab 设备端回读 216 → 217，构建号一致。' in install, 'Duo install record')
    readback(read(PHONE/'before.json'), read(PHONE/'after.json'))
    read(HOME/'metrics.py')
    read(HOME/'shock.py')
    ledger = PHONE/'shock-sequence.csv'
    if baseline_only:
        state, seq = 'baseline-only', []
    elif ledger.exists():
        state, seq = 'snapshot', sequence(read(ledger))
    else:
        state, seq = 'absent', []
    evidence = (PHONE/'exp3.log').read_text()
    sources, windows, planned = [], [], []
    last, seen = 0, set()
    runs = [dict(slot='', period=str(p), mode='normal', folder=f, started='', ended='')
            for f, p, _ in BASE] + seq
    for i, meta in enumerate(runs):
        name, period, mode = meta['folder'], int(meta['period']), meta['mode']
        d = PHONE/name
        try:
            for path in (d, d/'data', d/'data/flight.csv', d/'run.json', d/'launch.log'):
                check(path.resolve() == path, 'unexpected path alias')
            manifest(read(d/'run.json'), name, period, mode)
            raw = read(d/'data/flight.csv')
            digest = sha(raw)
            check(digest not in seen, 'duplicate flight.csv')
            seen.add(digest)
            rows = flight(raw, period, mode)
            launch(read(d/'launch.log'), name, period, len(rows))
            check(rows[0]['a'] > last, 'run clock reset or re-used trace')
            last = rows[-1]['p']
            if i < len(BASE):
                check(digest == BASE[i][2], 'standalone flight.csv changed')
                marker = f'Saving {d}\n'
                check(evidence.count(marker) == 1, 'baseline provenance')
                before, after = evidence.split(marker)
                proof = before.splitlines()[-3:] + [marker.rstrip()] + after.splitlines()[:12]
                finish = f'Validated rows {len(rows)}'
                check('Same Duo confirmed.' in proof[:3] and finish in proof[4:],
                      'standalone collector evidence')
                hashes[str(PHONE/'exp3.log')+'#'+name] = sha(
                    ('\n'.join(proof[:proof.index(finish)+1])+'\n').encode())
            stats = reduce_run(rows)
        except (ValueError, KeyError, OSError, TypeError, csv.Error) as err:
            raise ValueError(f'{name}: {err}') from err
        if i >= len(BASE):
            planned.append(stats)
        key = dict(slot=meta['slot'], id=14*(period+1), mode=mode, folder=name,
                   source='baseline' if i < len(BASE) else 'ledger')
        sources.append(dict(**meta, source=key['source'], id=key['id'], rows=len(rows),
                            flight_sha256=digest, warm_missing_t='|'.join(
                                f"{r['t']:.5f}" for r in rows if r['p'] <= 0)))
        windows.extend(dict(**key, **row) for row in stats.values())
    group_rows, contrasts = blocks(planned)
    return dict(ledger=state, slots=len(seq), sha256=hashes), sources, windows, group_rows, contrasts


def write_csv(path, rows, empty=()):
    fields = list(dict.fromkeys(k for r in rows for k in r)) or list(empty)
    with path.open('x', encoding='utf-8', newline='') as stream:
        out = csv.DictWriter(stream, fields, lineterminator='\n')
        out.writeheader()
        for r in rows:
            out.writerow({k: round(v, 8) if isinstance(v, float) else v for k, v in r.items()})


def summary(info, windows, groups, contrasts):
    text = ['# FX20 离线快照', '',
            f"独立基线 2 趟。序列状态 {info['ledger']}，已完成 {info['slots']}/20 个槽。"
            '仅完整四趟组计算差值。clear 和 direct 均仅用于诊断，不能推断等画质收益。', '',
            '|槽|机位|模式|窗口|帧/间隔|FPS|上屏 P95/P99 ms|流送 %|热级|最慢秒帧数|',
            '|---|---|---|---|---:|---:|---:|---:|---|---:|']
    for r in windows:
        if r['window'] in ('early', 'middle', 'late'):
            continue
        text.append(f"|{r['slot'] or '独立'}|{r['id']}|{r['mode']}|{r['window']}|{r['frames']}/{r['gaps']}|"
                    f"{r['fps']:.3f}|{r['p95_ms']:.3f}/{r['p99_ms']:.3f}|{r['streaming_pct']:.2f}|"
                    f"{r['thermal_path']}|{r.get('worst_1s','')}|")
    text.extend(['', '## 四趟组', '',
                 'A 为 normal，B 为该组诊断模式。正向 AB、反向 BA 均算 B−A，漂移按同模式后次减前次。'
                 'mixed_heat 表示热级混杂，仅保留描述值。差值单位与指标相同。', '',
                 '|组|机位|B|次序|槽|趟数|热级|状态|', '|---|---|---|---|---|---|---|---|'])
    for g in groups:
        text.append('|{group}|{id}|{diagnostic}|{order}|{slots}|{completed}/4|{heat}|{state}|'
                    .format(**dict(g, heat=g['heat'].replace('|','/'))))
    if contrasts:
        text.extend(['', '|组|窗口|指标|正向|反向|均差|A 漂移|B 漂移|',
                     '|---|---|---|---:|---:|---:|---:|---:|'])
        for r in contrasts:
            if r['window'] in ('formal','shock','core') and r['metric'] in (
                    'fps','worst_1s','p95_ms','p99_ms','streaming_pct','gpu_med_ms','cpu_p95_ms'):
                text.append('|{group}|{window}|{metric}|{forward_B_A:+.3f}|{reverse_B_A:+.3f}|'
                            '{mean_B_A:+.3f}|{normal_drift:+.3f}|{diag_drift:+.3f}|'.format(**r))
    else:
        text.extend(['', '无完整四趟组，正反差值与重复漂移均未测得。'])
    text.extend(['', '窗口口径、重叠估算和证据限制见上级 report.md。'
                 'preroll 单列缺戳，正式段只接收完整上屏序列。', ''])
    return '\n'.join(text)


def run(out, baseline_only):
    out = out.resolve()
    check(HOME in out.parents and not out.exists(), '--out must be a new directory under FX20')
    info, sources, windows, groups, contrasts = collect(baseline_only)
    doc = summary(info, windows, groups, contrasts)
    out.mkdir(parents=True, exist_ok=False)
    write_csv(out/'inputs.csv', sources)
    write_csv(out/'windows.csv', windows)
    write_csv(out/'blocks.csv', groups)
    empty = list(groups[0]) + ('window metric s0 s1 s2 s3 normal_avg diag_avg forward_B_A '
                              'reverse_B_A mean_B_A normal_drift diag_drift drift_envelope same_sign').split()
    write_csv(out/'contrasts.csv', contrasts, empty)
    (out/'summary.md').write_text(doc)
    (out/'manifest.json').write_text(json.dumps(info, indent=2, sort_keys=True)+'\n')
    print(f"FX20: baseline=2 slots={info['slots']}/20 complete={info['slots']//4}/5 "
          f"ledger={info['ledger']} out={out}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True, help='new directory inside FX20')
    parser.add_argument('--baseline-only', action='store_true', help='reproduce the two original standalone runs')
    args = parser.parse_args()
    try:
        run(args.out, args.baseline_only)
    except (ValueError, KeyError, TypeError, OSError, OverflowError, csv.Error) as err:
        sys.exit('REJECT: '+str(err))
