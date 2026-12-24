#!/usr/bin/env python3
"""planes · 由 A1 五库和 gi_deltas.json 复原 220 GI 诊断平面源文，供收件验证按指纹绑定。只读输入。

    python3 -B planes.py <gi_deltas.json> <A1 目录> <空输出目录>

写出 <输出>/<平面>/<库>.metal。复原算法只有行区间替换：edits[平面][库编号] 里每项
(i, j, 行号令牌) 从后往前把 A1 的第 i..j 行换成 lines[令牌]。这里不采信任何登记指纹，
产物是不是实机跑的那份，由 intake.py 拿它的 sha256 去对 route 记录。
"""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import msl219  # noqa: E402


def main(argv):
    spec = json.loads(Path(argv[1]).read_text(encoding='utf-8'))
    a1, out = Path(argv[2]), Path(argv[3])
    if out.exists() and any(out.iterdir()):
        print('输出目录非空，拒绝写入。')
        return 1
    print('gi_deltas.json sha256 %s' % msl219.sha256(msl219.read(argv[1])))
    for plane, per_lib in spec['edits'].items():
        for key, edits in per_lib.items():
            lib = msl219.LIBS[int(key) - 1]
            src = msl219.read(a1 / (lib + '.metal'))
            if msl219.sha256(src) != msl219.A1_SHA[lib]:
                print('A1 %s 指纹不符' % lib)
                return 1
            lines = src.splitlines(True)
            for i, j, token in reversed(edits):
                if not 0 <= i <= j <= len(lines):
                    print('区间越界 %s %s' % (plane, lib))
                    return 1
                lines[i:j] = [spec['lines'][token]]
            text = ''.join(lines)
            (out / plane).mkdir(parents=True, exist_ok=True)
            with open(out / plane / (lib + '.metal'), 'w', encoding='utf-8', newline='') as f:
                f.write(text)
            print('%s  %s/%s.metal' % (msl219.sha256(text), plane, lib))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
