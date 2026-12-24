#!/usr/bin/env python3
"""apply219 · 主线程用：对冻结 A1 五库调用某位作者的 transform，先验后写。

    python3 -B apply219.py <作者 patch.py> <split|on> <A1 目录> <输出目录> [--json 报告] [--allow-ray-kernel 名字]…

全部在内存里完成后才落盘。任何 FAIL 都不写文件，退出码 1。输出目录里已有同名
文件时拒绝覆盖。不碰 apple.metal 和 post.metal。导入无副作用。
"""
import importlib.util
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import msl219  # noqa: E402


def load(patch_path):
    spec = importlib.util.spec_from_file_location('duo219_patch_' + msl219.sha256(str(patch_path))[:8], patch_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not callable(getattr(mod, 'transform', None)):
        raise msl219.Drift('patch.py 没有 transform(src, mode)')
    return mod.transform


def build(transform, a1_dir, mode, allow=()):
    """返回 (输出 {库: 文本}, 发现列表)。契约性质逐库验证。"""
    bases, outs, pre = {}, {}, []

    def add(lib, msg):
        pre.append({'level': 'FAIL', 'cat': '契约', 'lib': lib, 'where': lib, 'msg': msg})

    order = list(msl219.LIBS)
    for lib in order:
        bases[lib] = msl219.read(Path(a1_dir) / (lib + '.metal'))
    for lib in order + order[::-1]:            # 正序再倒序，查跨调用状态和文件名依赖
        src = bases[lib]
        try:
            if transform(src, 'off') != src:
                add(lib, 'off 不是原文')
            out = transform(src, mode)
        except Exception as e:                  # 作者侧拒绝即视为该库无效
            add(lib, 'transform 抛出 %s: %s' % (type(e).__name__, e))
            continue
        if lib in outs:
            if outs[lib] != out:
                add(lib, '同一输入两次调用结果不同（存在跨调用状态）')
            continue
        outs[lib] = out
        if out == src:
            add(lib, '%s 模式输出等于原文，没有变量可测' % mode)
            continue
        try:
            again = transform(out, mode)
            add(lib, '对已改写文本再次应用未被拒绝' + ('' if again != out else '（原样返回也不符合防重断言）'))
        except Exception:
            pass
    return bases, outs, pre + msl219.check_texts(bases, outs, mode, tuple(allow))


def main(argv):
    allow, js, rest, i = [], None, [], 1
    while i < len(argv):
        if argv[i] == '--json':
            js, i = argv[i + 1], i + 2
        elif argv[i] == '--allow-ray-kernel':
            allow.append(argv[i + 1])
            i += 2
        else:
            rest.append(argv[i])
            i += 1
    if len(rest) != 4 or rest[1] not in ('split', 'on'):
        print(__doc__)
        return 2
    patch, mode, a1, outdir = rest
    outdir = Path(outdir)
    bases, outs, fs = build(load(patch), a1, mode, allow)
    failed = any(f['level'] == 'FAIL' for f in fs)
    lines = ['%s  %s.metal  (A %s)' % (msl219.sha256(outs[l]), l, msl219.A1_SHA[l][:12]) for l in msl219.LIBS if l in outs]
    print(msl219.render(fs, 'apply219 · %s · 模式 %s' % (patch, mode)))
    print('\n'.join(lines))
    if js:
        Path(js).write_text(json.dumps({'patch': str(patch), 'patch_sha256': msl219.sha256(msl219.read(patch)), 'mode': mode,
                                        'out_sha256': {l: msl219.sha256(t) for l, t in outs.items()},
                                        'findings': fs, 'blind': msl219.BLIND, 'written': not failed},
                                       ensure_ascii=False, indent=1), encoding='utf-8')
    if failed:
        print('有 FAIL，未写任何文件。该方案保持 A。')
        return 1
    clash = [l for l in outs if (outdir / (l + '.metal')).exists()]
    if clash:
        print('输出目录已有 %s，拒绝覆盖。' % clash)
        return 1
    outdir.mkdir(parents=True, exist_ok=True)
    for l, t in outs.items():
        with open(outdir / (l + '.metal'), 'w', encoding='utf-8', newline='') as f:
            f.write(t)
    print('已写 %d 个库到 %s' % (len(outs), outdir))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
