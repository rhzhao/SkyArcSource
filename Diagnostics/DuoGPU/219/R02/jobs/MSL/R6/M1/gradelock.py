#!/usr/bin/env python3
"""gradelock · 只加载冻结终稿 grade.py。指纹不是 1168d5df… 就拒绝，不回退、不兼容旧稿。

    import gradelock; grade = gradelock.load()             # 同目录的 grade.py
    grade = gradelock.load('/别处/grade.py')               # 核对另一端的副本
    python3 -B gradelock.py [路径…]                         # 逐个报告是否为终稿，任一不是则退出码 1

grade.py 是 M1 与 M5 的公共实现，本轮起不再修改。后续建议写在 receipt_guard.py 和 sync/ 里，不进 grade.py。
"""
import hashlib
import importlib.util
import sys
from pathlib import Path

FINAL = '1168d5df74fb7b4b1ecd28d2d138b591966a2de5e89c16950fc872ce0fb58146'
STALE = {'7786c394da29c247a41b5b38ef890d5e214bdcce3f0fce4205e00c1a9b17c648': 'R5 08:12 首稿，已被终稿取代'}


class Mismatch(Exception):
    pass


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path=None):
    path = Path(path) if path else Path(__file__).resolve().with_name('grade.py')
    h = digest(path)
    if h != FINAL:
        raise Mismatch('%s 不是 grade.py 终稿（%s…%s），拒绝使用' % (path, h[:12], '，' + STALE[h] if h in STALE else ''))
    spec = importlib.util.spec_from_file_location('grade_final_' + h[:8], path)
    mod = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(mod)
    return mod


if __name__ == '__main__':
    bad = 0
    for p in sys.argv[1:] or [Path(__file__).resolve().with_name('grade.py')]:
        h = digest(p) if Path(p).is_file() else '文件不存在'
        ok = h == FINAL
        bad += not ok
        print('%s  %s  %s' % ('终稿' if ok else '失配', h, p), STALE.get(h, '') if not ok else '')
    sys.exit(1 if bad else 0)
