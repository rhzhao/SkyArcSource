#!/usr/bin/env python3
"""只读扫描：把某位作者当前 patch.py 的五库输出在内存里过契约负控和合规检查，不落盘、不改候选。

    python3 -B scan_candidates.py <A1 目录> <证据目录> 名字=patch.py路径:模式[,模式][@选项=值+值;选项=值]…
    选项：allow-ray-kernel、waive、allow-missing、allow-bind；kw-s4-file=路径 把该文件文本作为 s4= 传给 transform（07/M2）
"""
import functools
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
        spec, _, optstr = spec.partition('@')
        opts = {k: tuple(v.split('+')) for k, _, v in (o.partition('=') for o in optstr.split(';') if o)}
        name, rest = spec.split('=', 1)
        path, modes = rest.rsplit(':', 1)
        psha = msl219.sha256(msl219.read(path))
        for mode in modes.split(','):
            t0 = time.time()
            try:
                tf = apply219.load(path)
                if 'kw-s4-file' in opts:
                    tf = functools.partial(tf, s4=msl219.read(opts['kw-s4-file'][0]))
                bases, outs, fs = apply219.build(tf, a1, mode, opts.get('allow-ray-kernel', ()),
                                                 opts.get('waive', ()), opts.get('allow-missing', ()), opts.get('allow-bind', ()))
                err = None
            except Exception as e:
                outs, fs, err = {}, [], '%s: %s' % (type(e).__name__, e)
            head = 'scan v2 · %s · %s · patch sha256 %s · 模式 %s · 选项 %s · %s · %.1fs' % (
                name, path, psha, mode, opts or '无', time.strftime('%Y-%m-%d %H:%M:%S %Z'), time.time() - t0)
            text = msl219.render(fs, head) if err is None else head + '\n加载或运行失败：' + err
            text += '\n' + '\n'.join('%s  %s.metal' % (msl219.sha256(t), l) for l, t in outs.items())
            (ev / ('cand-%s-%s.log' % (name, mode))).write_text(text + '\n', encoding='utf-8')
            (ev / ('cand-%s-%s.json' % (name, mode))).write_text(json.dumps(
                {'name': name, 'patch': path, 'patch_sha256': psha, 'mode': mode, 'options': opts, 'error': err,
                 'out_sha256': {l: msl219.sha256(t) for l, t in outs.items()}, 'findings': fs},
                ensure_ascii=False, indent=1), encoding='utf-8')
            c = [sum(f['level'] == k for f in fs) for k in ('FAIL', 'WARN')]
            print(name, mode, 'FAIL %d WARN %d' % tuple(c), err or '', flush=True)


if __name__ == '__main__':
    main(sys.argv)
