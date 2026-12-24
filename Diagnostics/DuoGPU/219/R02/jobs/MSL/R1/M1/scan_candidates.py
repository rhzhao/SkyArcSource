#!/usr/bin/env python3
"""只读扫描：把某位作者当前 patch.py 的五库输出在内存里过一遍合规检查，不落盘、不改候选。

    python3 -B scan_candidates.py <A1 目录> <证据目录> 名字=patch.py路径:模式[,模式]…
"""
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import apply219  # noqa: E402
import msl219  # noqa: E402


def main(argv):
    a1, ev = argv[1], Path(argv[2])
    for spec in argv[3:]:
        name, rest = spec.split('=', 1)
        path, modes = rest.rsplit(':', 1)
        psha = msl219.sha256(msl219.read(path))
        for mode in modes.split(','):
            t0 = time.time()
            try:
                bases, outs, fs = apply219.build(apply219.load(path), a1, mode)
                err = None
            except Exception as e:
                outs, fs, err = {}, [], '%s: %s' % (type(e).__name__, e)
            head = 'scan · %s · %s · patch sha256 %s · 模式 %s · %s · %.1fs' % (
                name, path, psha, mode, time.strftime('%Y-%m-%d %H:%M:%S %Z'), time.time() - t0)
            text = msl219.render(fs, head) if err is None else head + '\n加载或运行失败：' + err
            text += '\n' + '\n'.join('%s  %s.metal' % (msl219.sha256(t), l) for l, t in outs.items())
            (ev / ('cand-%s-%s.log' % (name, mode))).write_text(text + '\n', encoding='utf-8')
            (ev / ('cand-%s-%s.json' % (name, mode))).write_text(json.dumps(
                {'name': name, 'patch': path, 'patch_sha256': psha, 'mode': mode, 'error': err, 'findings': fs},
                ensure_ascii=False, indent=1), encoding='utf-8')
            c = [sum(f['level'] == k for f in fs) for k in ('FAIL', 'WARN')]
            print(name, mode, 'FAIL %d WARN %d' % tuple(c), err or '')


if __name__ == '__main__':
    main(sys.argv)
