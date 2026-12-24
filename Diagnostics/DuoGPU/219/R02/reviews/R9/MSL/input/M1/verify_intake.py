#!/usr/bin/env python3
"""verify_intake · 核一份 intake.json 是完整写出的，且运行数等于输入目录里实际的运行数。供 regrade.sh 区分“拒收”和“没跑完”。

    python3 -B verify_intake.py <intake.json> <批次目录>…      退出码 0 完整，1 不完整或对不上
"""
import json
import sys
from pathlib import Path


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
    if len(runs) != len(dirs) or {r.get('dir') for r in runs} != {str(d) for d in dirs}:
        print('运行数对不上：json 里 %d 个，目录里 %d 个' % (len(runs), len(dirs)))
        return 1
    if any('grade' not in r or 'fields' not in r for r in runs):
        print('有运行记录不完整')
        return 1
    print('完整：%d 个运行' % len(runs))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
