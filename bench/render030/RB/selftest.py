"""render030 · RB (Sprint217) 自测：仅 CPU，python3 -B，numpy FP32。不碰 Metal、GPU、设备，不写 D/proof。

1. 五库 × 三变体（r217 候选 / opt / r211 原样）应用补丁、重复注入拒绝、函数外逐字不变，
   输出到 D/jobs/RB/out/<variant>/<lib>.metal 并写 SHA256SUMS。
2. 把基线与补丁后 packet/swell 的“实际 MSL 文本”机械翻成 numpy FP32 求值（逐运算舍入，
   即 fp-contract=off；metal::fma 用 float64 精确积 + 一次舍入模拟），随机样本逐位对比。
3. 相位归因：theta 链在基线写法与 211 收缩写法下的 FP32 误差（对 float64 参照）随 t 的变化，
   以及常数 ω 是否因 k² 收缩改变。

用法：python3 -B selftest.py [N]   结果打印并写 D/jobs/RB/selftest.txt
"""
from pathlib import Path
import hashlib
import re
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import patch  # noqa: E402

PROOF = Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217/proof/M03stable')
J = Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217/jobs/RB')
LIBS = ('hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
F32, F64 = np.float32, np.float64
LOG = []


def say(*a):
    s = ' '.join(str(x) for x in a)
    print(s)
    LOG.append(s)


# ---------- MSL 文本 → numpy FP32 ----------
class V:
    def __init__(self, *c):
        if len(c) == 1:
            c = (c[0],) * 4   # 仅 float4(1.0)/float4(0.5) 形式的 splat
        self.c = [x if isinstance(x, np.ndarray) else F32(x) for x in c]

    def _op(self, o, f):
        oc = o.c if isinstance(o, V) else [o] * len(self.c)
        return V(*[f(a, b) for a, b in zip(self.c, oc)])

    __add__ = lambda s, o: s._op(o, lambda a, b: a + b)
    __sub__ = lambda s, o: s._op(o, lambda a, b: a - b)
    __mul__ = lambda s, o: s._op(o, lambda a, b: a * b)
    __radd__ = lambda s, o: s._op(o, lambda a, b: b + a)
    __rsub__ = lambda s, o: s._op(o, lambda a, b: b - a)
    __rmul__ = lambda s, o: s._op(o, lambda a, b: b * a)
    __neg__ = lambda s: V(*[-a for a in s.c])
    x = property(lambda s: s.c[0])
    y = property(lambda s: s.c[1])
    z = property(lambda s: s.c[2])
    w = property(lambda s: s.c[3])


def _map(f, a):
    return V(*[f(x) for x in a.c]) if isinstance(a, V) else f(a)


def _f32(x):
    return np.asarray(x, dtype=F32) if not isinstance(x, (float, int)) else F32(x)


ENV = {
    'V': V,
    'sin': lambda a: _map(lambda x: np.sin(_f32(x)), a),
    'cos': lambda a: _map(lambda x: np.cos(_f32(x)), a),
    'sqrt': lambda a: _map(lambda x: np.sqrt(_f32(x)), a),
    'dot': lambda a, b: sum((x * y for x, y in zip(a.c[1:], b.c[1:])), a.c[0] * b.c[0]),
}


def _fma1(a, b, c):
    return (F64(a) * F64(b) + F64(c)).astype(F32) if isinstance(a * b * c, np.ndarray) else F32(F64(a) * F64(b) + F64(c))


def _fma(a, b, c):
    if isinstance(a, V) or isinstance(b, V) or isinstance(c, V):
        n = max(len(v.c) for v in (a, b, c) if isinstance(v, V))
        g = lambda v, i: v.c[i] if isinstance(v, V) else v
        return V(*[_fma1(g(a, i), g(b, i), g(c, i)) for i in range(n)])
    return _fma1(a, b, c)


ENV['fma'] = _fma


def to_py(fn_text: str) -> str:
    s = re.sub(r'^//.*\n', '', fn_text, flags=re.M).replace('metal::', '')
    head, body = s.split(') {\n', 1)
    name = re.match(r'float3 (\w+)\(', head).group(1)
    args = re.findall(r'^\s+\w+ (\w+),?$', head, re.M)
    out = [f'def {name}({", ".join(args)}):']
    for line in body.rstrip('}\n').splitlines():
        line = line.strip()
        if not line:
            continue
        line = re.sub(r'\bfloat[234]\(', 'V(', line)
        if line.startswith('return '):
            out.append('    ' + line[:-1])
        else:
            m = re.match(r'[\w:]+ (\w+) = (.*);$', line)
            out.append(f'    {m.group(1)} = {m.group(2)}')
    return '\n'.join(out) + '\n'


def load_fns(src: str):
    ns = dict(ENV)
    p = patch._one(patch.PACKET_RE, src, 'packet').group(0)
    w = patch._one(patch.SWELL_RE, src, 'swell').group(0)
    exec(to_py(p), ns)
    exec(to_py(w), ns)
    return ns['packet'], ns['swell']


def cmp(tag, A, B):
    eq = all(np.array_equal(a.view(np.uint32), b.view(np.uint32)) for a, b in zip(A.c[:3], B.c[:3]))
    d = [float(np.max(np.abs(F64(a) - F64(b)))) for a, b in zip(A.c[:3], B.c[:3])]
    frac = float(np.mean(np.all([a.view(np.uint32) == b.view(np.uint32) for a, b in zip(A.c[:3], B.c[:3])], axis=0)))
    say(f'  {tag:<26} bitwise_all={eq} same_frac={frac:.6f} max|d| h={d[0]:.3e} sx={d[1]:.3e} sz={d[2]:.3e}')
    return eq


def main():
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 400000
    (J / 'tmp').mkdir(parents=True, exist_ok=True)
    say('# render030 RB selftest', 'N=', N, 'numpy', np.__version__)
    for v, (msl, msl_sha, spv, spv_sha, fmas) in patch.VARIANTS.items():
        say(f'variant {v}: msl {msl_sha[:16]} spv {spv_sha[:16]} spv_fma={patch._fma_count(spv.read_bytes())}')

    # 1. 五库应用
    srcs, outs = {}, {}
    for lib in LIBS:
        srcs[lib] = (PROOF / f'{lib}.metal').read_text()
    say('## 1 apply / reject / untouched')
    for v in patch.VARIANTS:
        od = J / 'out' / v
        od.mkdir(parents=True, exist_ok=True)
        fn_texts = set()
        for lib in LIBS:
            o = patch.apply_variant(srcs[lib], v)
            try:
                patch.apply_variant(o, v)
                raise SystemExit(f'FAIL {v}/{lib}: 重复注入未拒绝')
            except ValueError:
                pass
            for other in patch.VARIANTS:
                try:
                    patch.apply_variant(o, other)
                    raise SystemExit(f'FAIL {v}/{lib}: 跨变体重复注入未拒绝')
                except ValueError:
                    pass
            fn_texts.add(patch._one(patch.PACKET_RE, o, 'p').group(0) + patch._one(patch.SWELL_RE, o, 's').group(0))
            for key in ('g.sun.w', 'g.climate.x', 'g.atmosphere.x', 'surface_swell(', 'packet(', 'kernel ', 'vertex ', 'fragment ', '[[buffer(', 'intersect'):
                if o.count(key) != srcs[lib].count(key):
                    raise SystemExit(f'FAIL {v}/{lib}: {key} 计数变化')
            (od / f'{lib}.metal').write_text(o)
            outs[(v, lib)] = o
            say(f'  {v:<5} {lib:<11} ok  base {hashlib.sha256(srcs[lib].encode()).hexdigest()[:16]} -> {hashlib.sha256(o.encode()).hexdigest()[:16]}  fma={o.count("metal::fma(") - srcs[lib].count("metal::fma(")}')
        say(f'  {v}: 五库补丁后两函数文本一致 = {len(fn_texts) == 1}')
        with open(od / 'SHA256SUMS', 'w') as f:
            for lib in LIBS:
                f.write(f'{hashlib.sha256((od / f"{lib}.metal").read_bytes()).hexdigest()}  {lib}.metal\n')
    try:
        patch.apply('not a shader')
        raise SystemExit('FAIL: 非法输入未拒绝')
    except ValueError as e:
        say('  非法输入拒绝:', e)

    # 2. 数值
    say('## 2 FP32 numeric (fp-contract=off emulation; sin/cos = numpy float32, identical for all arms)')
    rng = np.random.default_rng(217)
    bp, bs = load_fns(srcs['hardware'])
    fns = {v: load_fns(outs[(v, 'hardware')]) for v in patch.VARIANTS}
    ripple = (V(0.106, 0.069, 0.043, 0.026), V(0.198, 0.276, 0.236, 0.406), V(-0.144, -0.118, -0.279, 0.082), V(3.24, 1.36, 4.91, 0.77))
    for R, T in ((2000.0, 600.0), (30000.0, 7200.0), (60000.0, 36000.0)):
        xz = V(rng.uniform(-R, R, N).astype(F32), rng.uniform(-R, R, N).astype(F32))
        t = rng.uniform(0, T, N).astype(F32)
        say(f' |xz|<={R:.0f} m, t<={T:.0f} s')
        A = bs(xz, t)
        Ap = bp(xz, t, *ripple)
        for v, (pp, ss) in fns.items():
            cmp(f'swell  base vs {v}', A, ss(xz, t))
            cmp(f'ripple base vs {v}', Ap, pp(xz, t, *ripple))

    # 3. 相位归因
    say('## 3 phase attribution (theta chain, swell wave set 1 & 2 + ripple)')
    waves = [(0.07, 0.032), (0.098, 0.027), (0.137, -0.024), (0.178, 0.115), (-0.066, 0.132), (0.24, 0.042), (0.169, -0.133), (0.045, 0.203),
             (0.198, -0.144), (0.276, -0.118), (0.236, -0.279), (0.406, 0.082)]
    nd = 0
    for kx, kz in waves:
        kx, kz = F32(kx), F32(kz)
        k2a = F32(kx * kx) + F32(kz * kz)
        k2f = F32(F64(kx) * F64(kx) + F64(F32(kz * kz)))
        wa = np.sqrt(np.sqrt(k2a) * F32(9.81))
        wf = np.sqrt(np.sqrt(k2f) * F32(9.81))
        nd += int(wa != wf)
    say(f'  omega 常数（基线 k²=kx*kx+kz*kz vs 211/opt k²=fma）: {nd}/12 个波长 ω 的 FP32 值不同')
    for T in (60.0, 600.0, 7200.0, 36000.0):
        px = rng.uniform(-30000, 30000, N).astype(F32)
        pz = rng.uniform(-30000, 30000, N).astype(F32)
        t = rng.uniform(0, T, N).astype(F32)
        ea, ef = [], []
        for kx, kz in waves:
            kx, kz = F32(kx), F32(kz)
            w = np.sqrt(np.sqrt(F32(kx * kx) + F32(kz * kz)) * F32(9.81))
            ref = F64(kx) * F64(px) + F64(kz) * F64(pz) - F64(w) * F64(t)
            tha = (kx * px + kz * pz) - w * t
            thf = (F64(-w) * F64(t) + F64(_fma1(kx, px, F32(kz * pz)))).astype(F32)
            ea.append(np.abs(F64(tha) - ref))
            ef.append(np.abs(F64(thf) - ref))
            dd = np.abs(F64(tha) - F64(thf))
        ea, ef = np.concatenate(ea), np.concatenate(ef)
        say(f'  t<={T:>7.0f}s |p|<=30km: theta err vs f64 rms base={np.sqrt(np.mean(ea**2)):.3e} max={ea.max():.3e} | 211-fused rms={np.sqrt(np.mean(ef**2)):.3e} max={ef.max():.3e} | last-wave base-vs-fused max={dd.max():.3e} rad')
    (J / 'selftest.txt').write_text('\n'.join(LOG) + '\n')


if __name__ == '__main__':
    main()
