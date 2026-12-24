"""作者 patch.py 的最小模板和 M1 的最小复现。不是候选，不进 bench219。

split 把 district_normal 原文克隆成 district_normal_duo219，landscape 改调克隆，
算法和数值路径不变，只多一个函数和一行标记。on 在此模板里与 split 相同，
作者替换成自己的单变量改写。

G3、F1、F2 复用时把下面两行 sys.path 指到 M1 目录，或由主线程把 msl219.py
放到各自 patch.py 旁边。导入无顶层副作用。
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import msl219  # noqa: E402


def _split(ed, lib):
    msl219.split_clone(ed, 'district_normal', 'landscape', expect=1)


def _on(ed, lib):
    _split(ed, lib)
    # 作者在这里做单变量改写，例如：
    # ed.anchor('旧文本', '新文本', within='district_normal_duo219', count=1)


transform = msl219.make_transform('M1demo', _split, _on)
