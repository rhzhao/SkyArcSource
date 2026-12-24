"""进包口径的最小正例：克隆 building_light，scene_ray 改调克隆。

这两个函数在 A 的 hardware 与 night 里文本相同，所以 night 可以逐函数对链；
template_patch.py 动的是 landscape，它在两库本就不同，进包口径下会被拒。
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import msl219  # noqa: E402


def _split(ed, lib):
    msl219.split_clone(ed, 'building_light', 'scene_ray', expect=1)


transform = msl219.make_transform('M1chain', _split, _split)
