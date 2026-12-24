"""Independent217 · RB · rb2 接线草案（未运行）。修复旧 RB / render030 接线中的断链。

和旧链路的区别（逐项对应 RN 报告与 render030 现状）：
  1. 基线不写死。旧 variants.py:17 把 orig 写死为 D/baseline（216），而旧 RB 报告针对
     D/proof/M03stable。本工具必须用 --base 指定目录，并用该目录的 SHA256SUMS 全量核对；
     provenance.json 记录基线目录与清单哈希。
  2. 六库全改或全不改：hardware、daylight、clear_dusk、nocturnal、night、apple。
     post.metal 原样复制。旧 integrate.py 的 exchange211 只交换前四库，night（iOS night_town
     回退）与 apple（关 RT / 模拟器）会留在旧实现上，同一帧里出现两种波形（反例 R5）。
  3. 清单只用平铺相对路径，在最终目录写完后生成；校验时“清单中每项存在 + 目录中没有清单外的
     .metal/.spv”。旧 build-q.sh 先按 ./macos/、./ios/ 子目录写清单、再手工平铺，导致 RN 反例 1。
  4. 等价门禁用 treecheck（表达式树 + FP32 位模式），并核对 SPIR-V 的 Fma 与 NoContraction 数均为 0。
  5. 互斥：输入里已有 RB/MB 标记（同锁 packet/swell）即拒绝；RA（facade_glass）可共存，
     但组合顺序要写进 provenance。
  6. 不变量：入口签名、[[buffer/texture/sampler(n)]]、tracer.intersect( 计数逐库不变；
     若基线满足 clear_dusk == daylight 的三处特化替换（pipeline.rs:267），输出也必须满足。
  7. 先写临时目录，全部通过后一次改名；任一失败不留半成品。

CLI:
  python3 -I wire.py --base DIR --gen GENDIR --out OUTDIR [--allow-ra]
GENDIR 内须有：q_wave.spv、q_probe.metal（macOS）、q_probe.ios.metal、SHA256SUMS、provenance.txt。
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import treecheck  # noqa: E402

LIBS = ('hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night', 'apple')
UNTOUCHED = ('post',)
MARK = '// Independent217 RB rb2 Rust-GPU'
EXCLUSIVE_MARKS = ('// render025 RB Rust-GPU', '// render030 RB Rust-GPU', MARK)
# MB（手写 MSL 水波）对输入做整文件 SHA 校验并锁同一锚点，见 RN 反例 6。此处按函数体特征拒绝。
MB_HINTS = ('render030 MB', 'render025 MB')
SPECIALIZE = (('g.sun.w', '0.24f'), ('g.climate.x', '0.0f'), ('g.atmosphere.x', '0.0f'))
INVARIANTS = (r'\[\[(?:texture|sampler|buffer)\(\d+\)\]\]',
              r'^(?:vertex|fragment|kernel)\s+\S+\s+\w+\(',
              r'tracer\.intersect\(')
GEN_FILES = ('q_wave.spv', 'q_probe.metal', 'q_probe.ios.metal', 'provenance.txt')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_manifest(d, required):
    d = Path(d)
    lines = (d / 'SHA256SUMS').read_text().splitlines()
    listed = {}
    for ln in lines:
        h, name = ln.split(None, 1)
        name = name.strip()
        if name.startswith('./'):
            name = name[2:]
        if '/' in name:
            raise SystemExit(f'清单 {d}/SHA256SUMS 含子目录路径 {name}（须平铺）')
        listed[name] = h
    for name, h in listed.items():
        p = d / name
        if not p.is_file():
            raise SystemExit(f'清单项缺失 {p}')
        if sha(p) != h:
            raise SystemExit(f'哈希不符 {p}')
    extra = sorted(p.name for p in d.iterdir()
                   if p.suffix in ('.metal', '.spv') and p.name not in listed)
    if extra:
        raise SystemExit(f'{d} 有清单外文件 {extra}')
    missing = [r for r in required if r not in listed]
    if missing:
        raise SystemExit(f'{d} 清单缺少 {missing}')
    return listed


def spirv_counts(spv):
    """返回 (GLSL.std.450 Fma 数, NoContraction 装饰数)。"""
    n = len(spv) // 4
    w = struct.unpack('<%dI' % n, spv[:4 * n])
    i, fma, nc = 5, 0, 0
    while i < n:
        op, wc = w[i] & 0xffff, w[i] >> 16
        if op == 12 and w[i + 4] == 50:      # OpExtInst … Fma
            fma += 1
        if op == 71 and w[i + 2] == 42:      # OpDecorate … NoContraction
            nc += 1
        i += max(wc, 1)
    return fma, nc


def generated_bodies(gen_src):
    """取出生成物中的 packet / swell，改成基线签名形式；不手改函数体。"""
    out = {}
    for name in ('packet', 'swell'):
        ms = list(re.finditer(treecheck.GEN_FN.format(name=name), gen_src, re.S))
        if len(ms) != 1:
            raise SystemExit(f'生成物 {name} 应唯一，实得 {len(ms)}')
        out[name] = ms[0]
    return out


def adapt(base_src, gen):
    """把基线 packet/swell 函数体换成生成物函数体（参数名按位置映射）。"""
    text = base_src
    for name in ('packet', 'swell'):
        bm = list(re.finditer(treecheck.BASE_FN.format(name=name), text, re.S | re.M))
        if len(bm) != 1:
            raise SystemExit(f'基线 {name} 应唯一，实得 {len(bm)}')
        bm = bm[0]
        bparams = re.findall(r'^\s+[\w:]+ (\w+),?$', bm.group('params'), re.M)
        g = gen[name]
        gparams = [p.split()[-1] for p in g.group('params').split(',')]
        if len(gparams) != len(bparams):
            raise SystemExit(f'{name} 参数个数不符')
        mapping = dict(zip(gparams, bparams))
        body = g.group('body')
        body = re.sub(r'\b(_\d+)\b', lambda m: mapping.get(m.group(1), 'rb2' + m.group(1)), body)
        body = re.sub(r'\b\w*?_packet\(', 'packet(', body)
        body = re.sub(r'(?<![\w:])(float[234]|sin|cos|sqrt|dot)\b', r'metal::\1', body)
        head = text[bm.start():bm.start('body')]
        text = text[:bm.start()] + f'{MARK} {name}\n' + head + body + text[bm.end('body'):]
    return text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--gen', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--allow-ra', action='store_true')
    a = ap.parse_args()
    base, gen, out = Path(a.base), Path(a.gen), Path(a.out)
    if out.exists():
        raise SystemExit(f'{out} 已存在，拒绝覆盖')

    base_list = read_manifest(base, [f'{x}.metal' for x in LIBS + UNTOUCHED])
    gen_list = read_manifest(gen, ['q_wave.spv', 'q_probe.metal', 'q_probe.ios.metal'])
    fma, nc = spirv_counts((gen / 'q_wave.spv').read_bytes())
    if fma or nc:
        raise SystemExit(f'SPIR-V 含 Fma={fma} / NoContraction={nc}，不是 rb2 主臂')
    if 'RUSTGPU_CODEGEN_ARGS=--no-spirv-opt' not in (gen / 'provenance.txt').read_text():
        raise SystemExit('provenance 未记录 --no-spirv-opt')
    mac = (gen / 'q_probe.metal').read_text()
    ios = (gen / 'q_probe.ios.metal').read_text()
    gm, gi = generated_bodies(mac), generated_bodies(ios)
    for name in ('packet', 'swell'):
        if gm[name].group('body') != gi[name].group('body'):
            raise SystemExit(f'macOS 与 iOS 译文的 {name} 函数体不同')

    outputs, report = {}, []
    for lib in LIBS:
        src = (base / f'{lib}.metal').read_text()
        if any(m in src for m in EXCLUSIVE_MARKS + MB_HINTS):
            raise SystemExit(f'{lib}.metal 已含 RB/MB 补丁，互斥')
        if '// render030 RA' in src and not a.allow_ra:
            raise SystemExit(f'{lib}.metal 已含 RA 补丁；确认组合后加 --allow-ra')
        ok, rows = treecheck.compare(src, mac)
        report += [f'[{lib}] {r}' for r in rows]
        if not ok:
            raise SystemExit(f'{lib}: 运算树与基线不同，拒绝接线\n' + '\n'.join(rows))
        new = adapt(src, gm)
        ok2, rows2 = treecheck.compare(new.replace(MARK + ' packet\n', '').replace(MARK + ' swell\n', ''), mac)
        if not ok2:
            raise SystemExit(f'{lib}: 适配后自检失败\n' + '\n'.join(rows2))
        for pat in treecheck.FORBIDDEN:
            if new.count(pat) != src.count(pat):
                raise SystemExit(f'{lib}: 新增了 {pat}')
        for pat in INVARIANTS:
            if re.findall(pat, src, re.M) != re.findall(pat, new, re.M):
                raise SystemExit(f'{lib}: 不变量 {pat} 改变')
        outputs[lib] = new

    def specialized(d):
        for k, v in SPECIALIZE:
            d = d.replace(k, v)
        return d
    bd = (base / 'daylight.metal').read_text()
    if (base / 'clear_dusk.metal').read_text() == specialized(bd):
        if outputs['clear_dusk'] != specialized(outputs['daylight']):
            raise SystemExit('clear_dusk == daylight 特化不变量被破坏')

    tmp = Path(tempfile.mkdtemp(prefix='.wire-', dir=out.parent))
    try:
        for lib, text in outputs.items():
            (tmp / f'{lib}.metal').write_text(text)
        for lib in UNTOUCHED:
            shutil.copyfile(base / f'{lib}.metal', tmp / f'{lib}.metal')
        names = sorted(p.name for p in tmp.iterdir())
        (tmp / 'SHA256SUMS').write_text(''.join(f'{sha(tmp / n)}  {n}\n' for n in names))
        (tmp / 'provenance.json').write_text(json.dumps({
            'arm': 'rb2',
            'base_dir': str(base.resolve()),
            'base_manifest_sha256': sha(base / 'SHA256SUMS'),
            'gen_dir': str(gen.resolve()),
            'gen_manifest_sha256': sha(gen / 'SHA256SUMS'),
            'libs_patched': list(LIBS),
            'libs_copied': list(UNTOUCHED),
            'treecheck': report,
            'spirv_fma': fma, 'spirv_nocontraction': nc,
            'allow_ra': a.allow_ra,
        }, ensure_ascii=False, indent=1))
        os.rename(tmp, out)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    print('OK', out)
    print('\n'.join(report))


if __name__ == '__main__':
    main()
