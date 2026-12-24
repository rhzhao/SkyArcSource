#!/usr/bin/env python3
"""frames_index · 把实机图批次对到实际运行的库和 M1 的检查结论。只读。

    python3 -B frames_index.py <frames/b219/images> <proof/src 的 bench219 目录> <M1 证据目录>

每个运行目录读 run.json、data/route218.csv 和 launch.log 的 Duo219 行，按 sha256
把库对回 A1 或 bench219/<ARM>/<lib>.metal，并核对 route 里的 library 编号与库名一致。
编号取自实际 219 源码 lab218.rs:240：Raster 0、Hardware 1、Daylight 2、ClearDusk 3、
Nocturnal 4、Night 5。scene.rs:1123-1127 只会写入 0–4。
"""
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import msl219  # noqa: E402

LIB_ID = {0: 'raster', 1: 'hardware', 2: 'daylight', 3: 'clear_dusk', 4: 'nocturnal', 5: 'night'}


def main(argv):
    images, bench, ev = Path(argv[1]), Path(argv[2]), Path(argv[3])
    known = {msl219.A1_SHA[l]: ('A', l) for l in msl219.LIBS + msl219.FROZEN}
    for f in sorted(bench.glob('*/*.metal')):
        known.setdefault(msl219.sha256(msl219.read(f)), (f.parent.name, f.stem))
    verdict = {}
    for f in sorted(ev.glob('proof-*.json')):
        fs = json.loads(f.read_text(encoding='utf-8'))['findings']
        verdict[f.stem[6:]] = 'FAIL %d · WARN %d' % tuple(sum(x['level'] == k for x in fs) for k in ('FAIL', 'WARN'))
    rows, bad = [], 0
    for run in sorted(p for p in images.glob('*/*') if (p / 'run.json').is_file()):
        meta = json.loads((run / 'run.json').read_text(encoding='utf-8'))
        seen, notes = Counter(), []
        route = run / 'data' / 'route218.csv'
        if route.is_file():
            with open(route, newline='') as fh:
                for r in csv.DictReader(fh):
                    seen[(int(r['library']), r['library_sha256'], r.get('library_origin', ''), r['requested'], r['actual'])] += 1
        libs = []
        for (lid, sha, origin, req, act), n in sorted(seen.items()):
            arm, lib = known.get(sha, ('?', '?'))
            if lib != LIB_ID.get(lid):
                notes.append('library=%d 与指纹所属库 %s 不符' % (lid, lib))
            if arm != origin or req != act or req != meta.get('arm'):
                notes.append('来源或选择不一致 origin=%s 指纹属 %s requested=%s actual=%s' % (origin, arm, req, act))
            libs.append('%d %s/%s %s… ×%d 帧' % (lid, arm, lib, sha[:12], n))
        if not seen:
            notes.append('没有 route218.csv 记录')
        log = run / 'launch.log'
        loaded = ''
        if log.is_file():
            m = re.search(r'^Duo219 requested=.*$', log.read_text(errors='replace'), re.M)
            if m:
                loaded = ' '.join(re.findall(r'\b(?:hardware|daylight|clear_dusk|nocturnal|night)=\S+', m.group(0)))
                for name, origin, sha in re.findall(r'\b(hardware|daylight|clear_dusk|nocturnal|night)=([^:\s]+):(\S+)', m.group(0)):
                    if sha != '-' and known.get(sha) != (origin, name):
                        notes.append('launch.log 的 %s=%s:%s… 对不上源文件' % (name, origin, sha[:12]))
        arm = meta.get('arm', '?')
        pngs = sorted(x.name for x in (run / 'data').glob('*.png')) if (run / 'data').is_dir() else []
        gps = len(list(run.rglob('*.gp219')))
        bad += bool(notes)
        rows.append({'run': str(run.relative_to(images)), 'id': meta.get('run'), 'arm': arm, 'period': meta.get('period'),
                     'quality': meta.get('quality'), 'weather': meta.get('weather'), 'route_libs': libs, 'loaded': loaded,
                     'png': pngs, 'gp219': gps, 'notes': notes,
                     'm1': 'A 原文' if seen and all(known.get(k[1], ('?',))[0] == 'A' for k in seen) else verdict.get(arm, '未检')})
    out = ['# b219 实机图 → 实际库 → M1 结论', '', '来源 `%s`，变体源 `%s`。' % (images, bench), '',
           '| 运行 | 臂 | 时段 | 画质 | route 记录的库（编号 臂/库 指纹 帧数） | 图 | gp219 | M1 静态结论 | 异常 |', '|---|---|---|---|---|---|---|---|---|']
    for r in rows:
        out.append('| %s | %s | %s | %s | %s | %d 张 %s | %d | %s | %s |' % (
            r['run'], r['arm'], r['period'], r['quality'], '；'.join(r['route_libs']) or '—', len(r['png']),
            (r['png'][0] + '…' + r['png'][-1]) if r['png'] else '', r['gp219'], r['m1'], '；'.join(sorted(set(r['notes']))) or '无'))
    nights = sorted({x.split('=', 1)[1] for r in rows for x in r['loaded'].split() if x.startswith('night=')})
    out += ['', '启动日志里 night 库的加载状态：%s（`-:-` 表示本次运行没有加载 night.metal）。' % (nights or '无记录'),
            '共 %d 个运行，%d 个有异常。结论只说明图是哪份库画的、那份库过没过静态检查，不说明图对不对。' % (len(rows), bad)]
    (ev / 'frames-index.md').write_text('\n'.join(out) + '\n', encoding='utf-8')
    (ev / 'frames-index.json').write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')
    print('\n'.join(out[-2:]))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
