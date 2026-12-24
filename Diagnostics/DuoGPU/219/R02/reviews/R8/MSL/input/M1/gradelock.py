#!/usr/bin/env python3
"""gradelock · 只执行已核过的那一份 grade.py 字节。指纹不是 1168d5df… 就拒绝，不回退旧稿。

    import gradelock; grade = gradelock.load()             # 同目录的 grade.py
    grade = gradelock.load('/别处/grade.py')
    python3 -B gradelock.py [路径…]                         # 逐个报告是否为终稿，任一不是则退出码 1

文件只读一次：读出的字节先算指纹，再对同一份字节 compile、exec。不二次读盘，不经 __pycache__，不接受符号链接。
grade.py 是 M1 与 M5 的公共实现，不再修改。新增判断写在 receipt_guard.py。
"""
import hashlib
import sys
import types
from pathlib import Path

FINAL = '1168d5df74fb7b4b1ecd28d2d138b591966a2de5e89c16950fc872ce0fb58146'
STALE = {'7786c394da29c247a41b5b38ef890d5e214bdcce3f0fce4205e00c1a9b17c648': 'R5 08:12 首稿，已被终稿取代'}


class Mismatch(Exception):
    pass


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path=None):
    path = Path(path) if path else Path(__file__).resolve().with_name('grade.py')
    if path.is_symlink() or not path.is_file():
        raise Mismatch('%s 是符号链接或不是普通文件，拒绝使用' % path)
    raw = path.read_bytes()
    h = hashlib.sha256(raw).hexdigest()
    if h != FINAL:
        raise Mismatch('%s 不是 grade.py 终稿（%s…%s），拒绝使用' % (path, h[:12], '，' + STALE[h] if h in STALE else ''))
    mod = types.ModuleType('grade_final_' + h[:8])
    mod.__file__ = str(path)
    exec(compile(raw, str(path), 'exec', dont_inherit=True), mod.__dict__)      # 执行的就是刚核过的字节
    return mod


if __name__ == '__main__':
    bad = 0
    for p in sys.argv[1:] or [Path(__file__).resolve().with_name('grade.py')]:
        q = Path(p)
        h = '符号链接' if q.is_symlink() else digest(q) if q.is_file() else '文件不存在'
        ok = h == FINAL
        bad += not ok
        print('%s  %s  %s' % ('终稿' if ok else '失配', h, p), STALE.get(h, '') if not ok else '')
    sys.exit(1 if bad else 0)
