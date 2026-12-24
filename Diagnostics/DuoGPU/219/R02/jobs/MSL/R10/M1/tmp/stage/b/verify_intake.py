#!/usr/bin/env python3
"""verify_intake · 核一份 intake.json：完整写出、运行与目录一一对应、每个运行恰好 13 个字段，且等级和类别能由字段重算出来。

    python3 -B verify_intake.py <intake.json> <批次目录>…      退出码 0 一致，1 不完整、对不上或被改过

重算规则与 intake.py 相同：有违例即拒收；有缺证或缺字段即缺证；不换库的臂是 A 基线记录；诊断臂 GP 是诊断取证
（带 M5 配对失败限制时为“诊断取证·M5 配对失败”）；其余正式臂最高到“静态与记录齐备·受限”。未知的状态、等级、类别一律不认。
"""
import json
import sys
from pathlib import Path

FIELDS = ('选臂', '单一库', '跨表序号', '选库规则', '库来源', '库源文', 'M1 静审', '诊断平面', '启动日志', '飞行状态', '结束状态', '文件指纹', '帧文件')
HOST_ARMS = ('A', 'VS', 'VO', 'V')


def regrade(r):
    f = r.get('fields')
    if not isinstance(f, dict) or set(f) != set(FIELDS) or any(not isinstance(v, dict) or v.get('state') not in ('已证', '缺证', '违例') for v in f.values()):
        return None, None
    states = {v['state'] for v in f.values()}
    if '违例' in states:
        g = '拒收'
    elif '缺证' in states:
        g = '缺证'
    elif r.get('arm') in HOST_ARMS:
        g = 'A 基线记录'
    elif r.get('arm') == 'GP':
        g = '诊断取证·M5 配对失败' if any('配对自报失败' in x for x in r.get('limits', [])) else '诊断取证'
    else:
        g = '静态与记录齐备·受限'
    c = '不可达' if g in ('拒收', '缺证') else '诊断观测' if g.startswith('诊断取证') else '同版资料'
    return g, c


def main(argv):
    try:
        j = json.loads(Path(argv[1]).read_text(encoding='utf-8'))
    except (OSError, ValueError) as e:
        print('读不出完整的 JSON：%s' % e)
        return 1
    dirs = set()
    for root in argv[2:]:
        root = Path(root)
        dirs |= {p.parent for p in list(root.glob('run.json')) + list(root.glob('*/run.json')) + list(root.glob('*/*/run.json'))}
    runs = j.get('runs') if isinstance(j, dict) else None
    if not isinstance(runs, list) or not str(j.get('tool', '')).startswith('intake '):
        print('不是 intake 的输出')
        return 1
    if not runs or not dirs:
        print('没有任何运行：空输入不算完整')
        return 1
    if len(runs) != len(dirs) or {r.get('dir') for r in runs} != {str(d) for d in dirs}:
        print('运行数对不上：json 里 %d 个，目录里 %d 个' % (len(runs), len(dirs)))
        return 1
    for r in runs:
        g, c = regrade(r)
        if g is None:
            print('%s 的字段不是完整的 13 项或状态非法' % r.get('dir'))
            return 1
        if r.get('grade') != g or r.get('class') != c:
            print('%s 的等级或类别与字段重算不符：记的是 %s / %s，重算是 %s / %s' % (r.get('dir'), r.get('grade'), r.get('class'), g, c))
            return 1
    rejected = sum(r['grade'] == '拒收' for r in runs)
    print('一致：%d 个运行，其中拒收 %d' % (len(runs), rejected))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
