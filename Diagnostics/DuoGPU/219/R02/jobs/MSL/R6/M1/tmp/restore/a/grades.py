#!/usr/bin/env python3
"""grades · 把某次 regrade 的 intake.json 汇成一张等级清单。只读输入。

    python3 -B grades.py <evidence/regrade-时刻 目录> <输出 .md>
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def main(argv):
    src, dst = Path(argv[1]), Path(argv[2])
    if dst.exists():
        print('%s 已存在，拒绝覆盖' % dst)
        return 1
    out = ['# 220、221 冻结实采 · 复算后的证据等级（M1 R6）', '',
           '来源 `%s`。输入只读，没有改动任何判分工具，没有读写 dry222a。' % src, '',
           '**任何等级都不含逐像素、命中、相机、同代快照、编译的结论**，这些对每个运行、每一帧都是缺证。等级也不是发布批准。', '',
           '证据类别四种：真正独立签章、同版资料、诊断观测、不可达。220、221 两个包都是先装后读，没有独立进包冻结，所以没有任何运行是“真正独立签章”；本轮新出的任何收据都晚于封包，不能替这两个历史包补证。', '',
           '| 等级 | 含义 |', '|---|---|',
           '| 静态与记录齐备（未验画质/命中/同代） | 运行记录 13 个字段全部已证，所跑的库有准入级 M1 收据 |',
           '| 静态与记录齐备·受限 | 同上，但收据是受限准入，或运行带限制（回读自冻、split 对照、night 混源） |',
           '| 诊断取证 | 记录全部已证，库是诊断平面或收据为诊断级。不得作为准入依据 |',
           '| A 基线记录 | 不换库的臂，记录全部已证，库是 A1 原文 |',
           '| 缺证 | 至少一个字段没有可核对的材料 |', '| 拒收 | 读到矛盾 |', '']
    for b in ('220', '221'):
        f = src / ('intake-' + b) / 'intake.json'
        if not f.is_file():
            continue
        j = json.loads(f.read_text(encoding='utf-8'))
        runs = j['runs']
        c = Counter(r['grade'] for r in runs)
        out += ['## 构建 ' + b, '', '%d 个运行、%d 个帧文件：%s。该构建 scene.rs 的选库代码与 218 逐字相同：%s。' % (
            len(runs), sum(len(r['frames']) for r in runs), '，'.join('%s %d' % kv for kv in sorted(c.items())), '是' if j['rule_checked_builds'].get(b) else '否'), '',
            '| 批次 | 臂 / 平面 | 运行数 | 等级 | 证据类别 | 未已证的字段 | 限制 |', '|---|---|---|---|---|---|---|']
        g = defaultdict(list)
        for r in runs:
            g[(r['dir'].split('/')[-2], r['arm'] + (' / ' + r['plane'] if r['plane'] else ''), r['grade'])].append(r)
        for (batch, arm, gr), rs in sorted(g.items()):
            miss = sorted({'%s(%s)' % (k, v['state']) for r in rs for k, v in r['fields'].items() if v['state'] != '已证'})
            lim = sorted({x[:40] for r in rs for x in r.get('limits', [])})
            out.append('| %s | %s | %d | %s | %s | %s | %s |' % (batch, arm, len(rs), gr, rs[0].get('class', '?'), '、'.join(miss) or '—', '；'.join(lim) or '—'))
        for p in j.get('pairs', []):
            out += ['', 'M5 配对报告 `%s`（转述）：自报 status=%s，release_approved=%s，review=%s。' % (p['file'].split('images/')[-1], p['self_status'], p['release_approved'], p['review'])]
        for a in j.get('archives', []):
            out += ['', 'M5 归档 `%s`（转述）：文件 %s；json %s；日志失败或待审行 %d 条。' % (a['dir'].split('images/')[-1], a['files'], a['json'], len(a['log_flags']))]
            out += ['  - ' + x for x in a['log_flags'][:6]]
        out.append('')
    dst.write_text('\n'.join(out) + '\n', encoding='utf-8')
    print('写出 %s，%d 行' % (dst, len(out)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
