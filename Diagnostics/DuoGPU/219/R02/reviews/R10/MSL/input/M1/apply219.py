#!/usr/bin/env python3
"""apply219 v5 · 主线程用：对冻结 A1 五库调用某位作者的 transform，先验后写。

    python3 -B apply219.py <作者 patch.py> <split|on> <A1 目录> <输出目录>
        [--json 报告] [--allow-ray-kernel 名字] [--waive 类别[:位置]] [--allow-missing 库] [--allow-bind 属性]… [--package] [--night-a1]

--night-a1 是 night 的原文回退：不采用补丁对 night 的改写，写出的 night.metal 就是 A1 原文，
并在报告里记 night_policy=a1。不带它时 night 必须逐字节等于 特化(候选 hardware, night)。

--package 是进包口径：不接受任何放行选项，必须给 --json，五库产物指纹写进报告的
cand_sha256 作为冻结值，之后用 msl219.py check … --package --frozen <该报告> 复核。

全部在内存里完成后才落盘。任何 FAIL 都不写文件，退出码 1。输出目录必须不存在
或为空。不碰 apple.metal 和 post.metal。导入无副作用。
"""
import importlib.util
import json
import time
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


def _rejects(call):
    """True 表示被拒（抛任何异常）。"""
    try:
        call()
    except Exception:
        return True
    return False


def contract(transform, bases, frozen, mode, allow_missing=()):
    """CONTRACT 的 transform 契约负控。返回 (输出 {库: 文本}, FAIL 列表)。"""
    outs, pre = {}, []

    def add(lib, msg, level='FAIL'):
        pre.append({'level': level, 'cat': '契约', 'lib': lib, 'where': lib, 'msg': msg})

    other_mode = 'split' if mode == 'on' else 'on'
    order = [l for l in msl219.LIBS if l in bases and l not in allow_missing]
    for lib in allow_missing:
        add(lib, '【已豁免】该库不调用 transform，运行时回 A', 'WARN')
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
            on = out if mode == 'on' else transform(src, 'on')
            if transform(src) != on:
                add(lib, '省略 mode 的结果不等于 mode="on"')
        except Exception as e:
            add(lib, '默认参数调用失败 %s: %s' % (type(e).__name__, e))
        try:
            other = transform(src, other_mode)
        except Exception:
            other = None
        if not _rejects(lambda: transform(src, 'invalid')):
            add(lib, '非法 mode 未被拒绝')
        if not _rejects(lambda: transform(out, mode)):
            add(lib, '对已改写文本再次应用未被拒绝')
        if not _rejects(lambda: transform(out, other_mode)):
            add(lib, '%s 输出上叠加 %s 未被拒绝' % (mode, other_mode))
        if other is not None and other != src and not _rejects(lambda: transform(other, mode)):
            add(lib, '%s 输出上叠加 %s 未被拒绝' % (other_mode, mode))
        for name, bad in (('末尾多一个换行', src + '\n'),
                          ('一处标识符被改名', src.replace('rayBound_3', 'rayBound_x'))):
            if bad != src and not _rejects(lambda: transform(bad, mode)):
                # CONTRACT 只要求锚点漂移拒绝。不验整库指纹的补丁只能经本脚本喂 A1 原文
                add(lib, '漂移输入（%s）未被拒绝：补丁不验输入指纹，只能经 apply219 使用' % name, 'WARN')
    for lib, text in frozen.items():           # apple/post 不动：拒绝或原样返回都算，改写才算违约
        try:
            if transform(text, mode) != text:
                add(lib, '喂入 %s.metal 被改写' % lib)
        except Exception:
            pass
    return outs, pre


def build(transform, a1_dir, mode, allow=(), waive=(), allow_missing=(), allow_bind=(), package=False, night_a1=False):
    """返回 (A1 文本, 输出 {库: 文本}, 发现列表)。"""
    bases = {l: msl219.read(Path(a1_dir) / (l + '.metal')) for l in msl219.LIBS}
    frozen = {l: msl219.read(Path(a1_dir) / (l + '.metal')) for l in msl219.FROZEN}
    # night 原文回退：根本不对 night 调用 transform，直接取 A1 原文。不改 night 或拒绝 night 的补丁因此可以装配
    skip = tuple(allow_missing) + (('night',) if night_a1 else ())
    outs, pre = contract(transform, bases, frozen, mode, skip)
    for lib in msl219.LIBS + msl219.FROZEN:      # A1 七库原字节先核：五库加 apple、post
        text = bases.get(lib, frozen.get(lib))
        if text is None or msl219.sha256(text) != msl219.A1_SHA[lib]:
            pre.append({'level': 'FAIL', 'cat': '原文', 'lib': lib, 'where': lib, 'msg': 'A1 基准的 %s 缺失或不是冻结原文' % lib})
    if night_a1:
        outs['night'] = bases['night']
        pre = [f for f in pre if not (f['lib'] == 'night' and '已豁免' in f['msg'])]
        pre.append({'level': 'WARN', 'cat': '契约', 'lib': 'night', 'where': 'night', 'msg': 'night 逐库原文回退：未对 night 调用 transform，写出的是 A1 原文。hardware 若为候选即为混源'})
    return bases, outs, pre + msl219.check_texts(bases, outs, mode, tuple(allow), tuple(waive), tuple(allow_missing), tuple(allow_bind), package, night_a1)


def main(argv):
    opts = {'--allow-ray-kernel': [], '--waive': [], '--allow-missing': [], '--allow-bind': [], '--json': []}
    rest, i, package, night_a1 = [], 1, False, False
    while i < len(argv):
        if argv[i] == '--package':
            package, i = True, i + 1
        elif argv[i] == '--night-a1':
            night_a1, i = True, i + 1
        elif argv[i] in opts:
            opts[argv[i]].append(argv[i + 1])
            i += 2
        else:
            rest.append(argv[i])
            i += 1
    if len(rest) != 4 or rest[1] not in ('split', 'on'):
        print(__doc__)
        return 2
    patch, mode, a1, outdir = rest
    outdir = Path(outdir)
    if outdir.exists() and (not outdir.is_dir() or any(outdir.iterdir())):
        print('输出目录 %s 已存在且非空，拒绝写入。' % outdir)
        return 1
    stage = outdir.parent / (outdir.name + '.staging')
    # 报告路径预检：不得已存在、不得是链接、不得落在输出或暂存目录里、不得与任何输入同路径、彼此不得重复
    inputs = {Path(patch).resolve()} | {(Path(a1) / (l + '.metal')).resolve() for l in msl219.LIBS + msl219.FROZEN}
    seen = set()
    for js in opts['--json']:
        q = Path(js)
        real = q.resolve()
        if q.exists() or q.is_symlink() or real in inputs or real in seen or outdir.resolve() in real.parents or stage.resolve() in real.parents:
            print('报告路径 %s 不可用：已存在、是链接、与输入或其他报告重名，或落在输出目录内。' % js)
            return 1
        seen.add(real)
    if stage.exists():
        print('暂存目录 %s 已存在，拒绝写入。' % stage)
        return 1
    if package and not opts['--json']:
        print('进包口径必须给 --json 记录冻结指纹。')
        return 1
    bases, outs, fs = build(load(patch), a1, mode, opts['--allow-ray-kernel'], opts['--waive'], opts['--allow-missing'], opts['--allow-bind'], package, night_a1)
    failed = any(f['level'] == 'FAIL' for f in fs)
    print(msl219.render(fs, 'apply219 v5 · %s · 模式 %s%s' % (patch, mode, ' · 进包' if package else '')))
    print('\n'.join('%s  %s.metal  (A %s)' % (msl219.sha256(outs[l]), l, msl219.A1_SHA[l][:12]) for l in msl219.LIBS if l in outs))
    def report(written):
        for js in opts['--json']:
            Path(js).write_text(json.dumps({'patch': str(patch), 'patch_sha256': msl219.sha256(msl219.read(patch)), 'mode': mode,
                                            'tool': 'apply219 R5', 'schema': 5, 'tool_build': 'R8', 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'package': package,
                                            'night_policy': 'a1' if night_a1 else 'chain', 'allow_bind': opts['--allow-bind'],
                                            'cand_sha256': {l: msl219.sha256(t) for l, t in outs.items()},
                                            'waive': opts['--waive'], 'allow_missing': opts['--allow-missing'],
                                            'allow_ray_kernel': opts['--allow-ray-kernel'],
                                            'out_sha256': {l: msl219.sha256(t) for l, t in outs.items()},
                                            'frozen': {l: msl219.sha256(t) for l, t in outs.items()},
                                            'frozen_from': {'kind': 'apply', 'sha256': msl219.sha256(msl219.read(patch)), 'tool': 'apply219 R5'},
                                            'findings': fs, 'blind': msl219.BLIND, 'written': written},
                                           ensure_ascii=False, indent=1), encoding='utf-8')
    if failed:
        report(False)
        print('有 FAIL，未写任何文件。该方案保持 A。')
        return 1
    # 先写进暂存目录，五库全部写完并回读一致后再整体改名成输出目录，最后才发布成功报告。
    # 中途任何失败都删掉暂存目录，不留下部分产物，也不会有 written=true 的报告。
    import os
    import shutil
    try:
        stage.mkdir(parents=True)
        for l, t in outs.items():
            if os.environ.get('APPLY219_TEST_FAIL_AT') == l:        # 只供负控注入写入失败，只会让结果更差
                raise OSError('负控注入：写 %s 失败' % l)
            with open(stage / (l + '.metal'), 'w', encoding='utf-8', newline='') as f:
                f.write(t)
        back = [l for l, t in outs.items() if msl219.read(stage / (l + '.metal')) != t]      # 关闭后回读
        if back:
            raise OSError('回读不一致 %s' % back)
        if outdir.exists():
            outdir.rmdir()
        stage.rename(outdir)
    except OSError as e:
        shutil.rmtree(stage, ignore_errors=True)
        report(False)
        print('写出失败：%s。暂存目录已删，报告记 written=false。' % e)
        return 1
    report(True)
    print('已写 %d 个库到 %s' % (len(outs), outdir))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
