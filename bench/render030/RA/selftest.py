"""render030 RA 离线 CPU 自测（无编译、无 GPU）。用法：python3 -B selftest.py OUTDIR
1) 五库 apply：确定性、重复注入拒绝、facade_glass 以外逐字不变、头段逐字保留、调用/读取计数（patch 内断言）。
2) 生成函数 gen/fglass_probe.macos.metal 与 ios 逐字相同。
3) 数值对照（numpy float32 仿真，非 Metal）：生成函数体机械翻译为 Python；原尾段按 Naga MSL 逐式转写。
   fma 以 float64 求积和后单次舍入到 f32 模拟；pow/powr 同实现。输出最大绝对/相对差与不一致计数。
"""
import hashlib, json, re, sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import patch  # noqa: E402

P = Path('/Volumes/SkyArcStorage/Diagnostics/Sprint217/proof/M03stable')
LIBS = ['hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night']
F = np.float32


class V:
    def __init__(self, *a):
        self.v = np.array(a[0] if len(a) == 1 else a, dtype=np.float32)
    x = property(lambda s: s.v[0]); y = property(lambda s: s.v[1]); z = property(lambda s: s.v[2])
    def _o(s, o): return o.v if isinstance(o, V) else F(o)
    def __add__(s, o): return V(s.v + s._o(o))
    __radd__ = __add__
    def __sub__(s, o): return V(s.v - s._o(o))
    def __rsub__(s, o): return V(s._o(o) - s.v)
    def __mul__(s, o): return V(s.v * s._o(o))
    __rmul__ = __mul__
    def __truediv__(s, o): return V(s.v / s._o(o))
    def __rtruediv__(s, o): return V(s._o(o) / s.v)


def _v(x): return x.v if isinstance(x, V) else F(x)
def _wrap(r, *a): return V(r) if any(isinstance(t, V) for t in a) else F(r)
def fma(a, b, c): return _wrap((np.float64(_v(a)) * np.float64(_v(b)) + np.float64(_v(c))).astype(np.float32), a, b, c)
def powr(a, b): return F(np.float64(a) ** np.float64(b))
pow_ = powr
def abs_(a): return _wrap(np.abs(_v(a)), a)
def clamp(a, lo, hi): return F(min(max(F(a), F(lo)), F(hi)))
def fmin(a, b): return F(min(F(a), F(b)))
def fmax(a, b): return F(max(F(a), F(b)))
def fract(a): return _wrap(_v(a) - np.floor(_v(a)), a)
def smoothstep(e0, e1, x):
    t = clamp((F(x) - F(e0)) / (F(e1) - F(e0)), 0.0, 1.0)
    return t * t * (F(3.0) - F(2.0) * t)
def mix(a, b, t):
    return _wrap(_v(a) + (_v(b) - _v(a)) * _v(t), a, b, t)
def dot(a, b):  # 原式 metal::dot：按分量积和，次序 x,y,z（实际 Metal 可能收缩，属未验）
    return F(F(F(a.x * b.x) + F(a.y * b.y)) + F(a.z * b.z))
def sat(v): return clamp(v, 0.0, 1.0)
def sq(v): return F(v) * F(v)
def curb_line(d, hw, px):
    r = fmax(0.012, F(px) * F(0.5)); s = sat(F(hw) / r)
    return (F(1.0) - smoothstep(F(hw) - r, F(hw) + r, abs_(d))) * s


def original_tail(eye, n, ray, p, tint, light, fp, framed, exposure, refl, nds, sun_a, swb, optx, tw, scol, sun_b, swf, blend, pitch=None):
    """B 五库 facade_glass 尾段逐式转写（括号即原式结合次序）。"""
    c169 = sat(abs_(dot(eye, n)))
    fresnel = F(0.055) + (F(0.945) * pow_(F(1.0) - c169, 5.0))
    c183 = sat(dot(ray, sun_a))
    gloss = F(0.0) if nds else pow_(c183, F(1650.0) / (F(1.0) + (fmin(fp, 3.0) * F(2.0))))
    back = (tint * (F(0.28) + (F(0.23) * F(swb)))) + V(0.009, 0.016, 0.021)
    clear = F(1.0) - smoothstep(0.049, 0.084, tint.x)
    fw = (F(0.25) + (F(0.39) * clear)) if F(optx) > 0.5 else (F(0.15) + (F(0.18) * clear))
    glass = mix(back * (F(0.5) + (F(0.71) * F(exposure))),
                refl * (F(1.0) - (F(tw) * (F(0.43) - (F(0.52) * smoothstep(0.0, 0.46, exposure))))),
                mix(fw, F(0.965), fresnel)) + (((((scol * gloss) * F(light)) * smoothstep(0.0, 0.07, dot(n, sun_b))) * (F(0.69) + (F(1.6) * fresnel))) * F(blend))
    if framed:
        occ = smoothstep(0.103, 0.131, tint.x) * sq(F(1.0) - F(swf))
        return glass + ((V(0.63, 0.34, 0.14) * occ) * (F(1.0) - fresnel))
    cells = V((p.z if abs_(n.x) > abs_(n.z) else p.x), p.y) / V(2.55, 3.35)
    joint = abs_(fract(cells) - V(0.5, 0.5))
    mullion = fmax(curb_line(joint.x, 0.009, F(fp) / F(2.55)), curb_line(joint.y, 0.009, F(fp) / F(3.35)))
    return mix(glass, V(0.024, 0.036, 0.051), (F(0.67) * mullion) * (F(1.0) - smoothstep(0.15, 0.56, fp)))


def translate_generated(path=None):
    """把生成函数体机械翻译为 Python 函数 gen_tail（只做语法替换，不改运算）。"""
    text = Path(path or HERE / 'gen/fglass_probe.macos.metal').read_text()
    m = re.search(r'static __attribute__\(\(noinline\)\)\nfloat3 _\d+\(([^)]*)\)\n\{\n(.*?)\n\}\n', text, re.S)
    params = [x.rsplit(' ', 1)[1] for x in m.group(1).split(', ')]
    lines, ind, out = m.group(2).split('\n'), 1, []
    lit = re.compile(r'(?<![\w.])(\d+\.\d+(?:e[-+]?\d+)?)')
    for raw in lines:
        s = raw.strip()
        if s == '{':
            ind += 1; out.append('    ' * ind + 'pass'); continue
        if s == '}':
            ind -= 1; continue
        if s == 'else':
            out.append('    ' * ind + 'else:'); continue
        s = s.replace('fast::', '').replace('float3(', 'V(').replace('float2(', 'V(')
        s = re.sub(r'\babs\(', 'abs_(', s); s = re.sub(r'\bmin\(', 'fmin(', s); s = re.sub(r'\bmax\(', 'fmax(', s)
        s = lit.sub(r"F('\1')", s)
        if s.startswith('if ('):
            out.append('    ' * ind + 'if ' + s[3:] + ':'); continue
        s = re.sub(r'^(?:float3?|float2|bool) (_\d+);$', r'\1 = None', s)
        s = re.sub(r'^(?:float3?|float2|bool) (_\d+) = ', r'\1 = ', s)
        s = s.rstrip(';')
        out.append('    ' * ind + s)
    src = 'def gen_tail(' + ', '.join(params) + '):\n' + '\n'.join(out) + '\n'
    ns = dict(globals()); exec(src, ns)
    return ns['gen_tail'], src


def numeric(n_cases, seed=217):
    gen_tail, src = translate_generated()
    rng = np.random.default_rng(seed)
    def unit():
        v = rng.normal(size=3); v /= np.linalg.norm(v); return V(v.astype(np.float32))
    worst_abs, worst_rel, diff, nan = 0.0, 0.0, 0, 0
    for i in range(n_cases):
        eye, n, sun = unit(), unit(), unit()
        dn = F(dot(eye, n)); ray = V((eye.v - F(2.0) * dn * n.v).astype(np.float32))
        p = V(rng.uniform(-4000, 4000, 3).astype(np.float32)); p.v[1] = F(rng.uniform(0, 600))
        if i % 7 == 0:  # 竖梃边缘附近
            p.v[0] = F(np.round(p.v[0] / 2.55) * 2.55 + rng.normal() * 0.02)
        tint = V(rng.uniform(0, 0.2, 3).astype(np.float32))
        args = dict(eye=eye, n=n, ray=ray, p=p, tint=tint, light=F(rng.uniform(0, 1.5)), fp=F(10 ** rng.uniform(-3, 1)),
                    framed=bool(i % 3 == 0), exposure=F(rng.uniform(0, 1.2)), refl=V(rng.uniform(0, 2, 3).astype(np.float32)),
                    nds=bool(i % 11 == 0), sun_a=sun, swb=F(rng.uniform(0, 1)), optx=F(rng.choice([0.0, 1.0])),
                    tw=F(rng.uniform(0, 1)), scol=V(rng.uniform(0, 1.2, 3).astype(np.float32)), sun_b=sun,
                    swf=F(rng.uniform(0, 1)), blend=F(rng.uniform(0, 1)), pitch=V(2.55, 3.35))
        a = original_tail(*args.values()).v
        b = gen_tail(*args.values()).v
        if not (np.isfinite(a).all() and np.isfinite(b).all()):
            nan += 1; continue
        d = np.abs(a.astype(np.float64) - b)
        if (d > 0).any():
            diff += 1
        worst_abs = max(worst_abs, float(d.max()))
        worst_rel = max(worst_rel, float((d / np.maximum(np.abs(a), 1e-6)).max()))
    return dict(cases=n_cases, differing=diff, nonfinite=nan, max_abs=worst_abs, max_rel=worst_rel), src


def main(outdir):
    out = Path(outdir); (out / 'patched').mkdir(parents=True, exist_ok=True)
    rep = {'libs': {}}
    g = HERE / 'gen'
    rep['gen_macos_eq_ios'] = (g / 'fglass_probe.macos.metal').read_bytes() == (g / 'fglass_probe.ios.metal').read_bytes()
    for lib in LIBS:
        s = (P / f'{lib}.metal').read_text()
        r1, r2 = patch.apply(s), patch.apply(s)
        try:
            patch.apply(r1); dup = 'NOT REJECTED'
        except ValueError as e:
            dup = f'rejected: {e}'
        m0 = patch.FN_RE.search(s); m1 = patch.FN_RE.search(r1)
        helper_len = r1.index('metal::float3 facade_glass(') - m0.start()
        pre_ok = r1[:m0.start()] == s[:m0.start()]
        post_ok = r1[m1.end():] == s[m0.end():]
        head_ok = m1.group(0).split('    return skyarc_rgpu_facade_glass_tail(')[0].startswith(
            m0.group(0)[:m0.group(0).index('    float _e169 = sat(') if '_e169' in m0.group(0) else 0])
        (out / 'patched' / f'{lib}.metal').write_text(r1)
        rep['libs'][lib] = dict(deterministic=r1 == r2, duplicate=dup, outside_unchanged=pre_ok and post_ok,
                                head_verbatim=head_ok, helper_chars=helper_len,
                                base_sha256=hashlib.sha256(s.encode()).hexdigest(),
                                out_sha256=hashlib.sha256(r1.encode()).hexdigest(),
                                lines_delta=r1.count('\n') - s.count('\n'))
    num, src = numeric(int(sys.argv[2]) if len(sys.argv) > 2 else 20000)
    rep['numeric_fp32_emulation'] = num
    (out / 'gen_tail_translated.py').write_text(src)
    (out / 'selftest.json').write_text(json.dumps(rep, indent=1, ensure_ascii=False))
    print(json.dumps(rep, indent=1, ensure_ascii=False))
    ok = rep['gen_macos_eq_ios'] and all(v['deterministic'] and v['duplicate'].startswith('rejected')
                                         and v['outside_unchanged'] and v['head_verbatim'] for v in rep['libs'].values())
    print('PASS' if ok else 'FAIL'); sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main(sys.argv[1])
