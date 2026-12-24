"""render020 · 手写 MSL 乙 · 跨音速凝结云激波的无贡献噪声跳过。

API: apply(src: str) -> str
  src 为 Naga 由 Dev 生成的完整 MSL。返回整份代码，只做两处插入：
  1. 在 `float condensate(` 之前插入同目录 pulse.metal 的 skyarc_pulse_keep()；
  2. 在 condensate 的 `if ((!(wingHere) && !(wake)) && !(cone)) { return 0.0; }`
     之前插入一次调用，按返回位重写 wingHere / wake / cone 三个布尔量。
  condensate 其余语句、三次 noise3_、mist_volume 的格点步进、抖动、样本次序、
  积分、光照和收尾逐字不动。

为何画面不变（证明见 pulse.metal 头注释，CPU 反例搜索见 --test）：
  · 某支被清掉，仅当该支某个因子与 vapor 无关地恰为 0，原式只会加 +0；
  · 三支都被清掉，仅当三支上界之和 <= .0029。condensate 只有 mist_volume 一处
    调用，结果只进入 `if (d > 0.003) {…}`，故该样本原本就不被采用。
  脚本断言了这两个前提（唯一调用、0.003 门、结果不逃出 if 块）。

不依赖整文件哈希或 Naga 编号：condensate 先归一化（_eN 按首次出现重编号，
名字去掉 _N 后缀），与冻结 190（Diagnostics/0.10.19/metal/variants/A.metal）
提取的 FROZEN 逐字比对；实参名由归一化与实际文本逐词对齐反查。凝结公式任何
常数、次序或调用变化都会断言失败，须重新推导上界并复核。暮光改 mist_volume
光照或收尾、其他函数增删引起的重编号均不影响匹配。

CLI:
  python3 pulse.py BASE.metal OUT.metal   写出替换后整份代码并打印前后 sha256
  python3 pulse.py --test BASE.metal      解析、变异、上界反例搜索（纯 CPU）
"""
from pathlib import Path
import hashlib
import math
import random
import re
import sys

HERE = Path(__file__).resolve().parent
HELPER = 'skyarc_pulse_keep'
LOCAL = 'skyarc_keep'
GATE = 0.003          # mist_volume: if (d > 0.003)
QUIET = 0.0029        # pulse.metal: total > 0.0029

# 冻结 190 condensate 的归一化形式。
FROZEN = """\
float condensate(
    metal::float3 p,
    constant Globals& g,
    metal::texture2d<float, metal::access::sample> noise_tex,
    metal::sampler repeat_samp
) {
    float d = 0.0;
    metal::float4 pulse = g.pulse;
    float z = p.z;
    float x = metal::abs(p.x);
    float t = g.eye.w;
    float _e0 = sat((x - 1.15) / 6.54);
    float lip = -4.6 + (_e0 * 6.92);
    float chord = (z - lip) / (7.87 - (6.41 * _e0));
    if (((pulse.x + pulse.y) <= 0.005) && ((((x <= 0.72) || (x > 8.3)) || (chord < -0.13)) || (chord > 1.31))) {
        return 0.0;
    }
    float _e1 = g.aero.x;
    float _e2 = sat(_e1);
    float _e3 = g.engine.w;
    float top = (_e3 >= 0.0) ? 1.0 : -1.0;
    float base = (p.y - (0.39 - (0.59 * _e0))) * top;
    bool wingHere = ((((((_e2 > 0.006) && (x > 1.03)) && (x < 8.21)) && (chord > -0.35)) && (chord < (0.632 + (0.57 * _e2)))) && (base > (-0.59 - (0.81 * _e2)))) && (base < (0.89 + (2.12 * _e2)));
    float _e4 = g.aero.y;
    float yy = p.y + ((z - 1.0) * metal::clamp(_e4, -0.28, 0.28));
    float _e5 = g.aero.z;
    float slip = metal::clamp(_e5, -0.14, 0.14);
    float r = metal::length(metal::float2(p.x - (z * slip), yy * 1.18));
    float plume = (z - 4.5) - (3.0 * pulse.z);
    bool shock = (pulse.x + pulse.y) > 0.005;
    bool wake = (((shock && (pulse.y > 0.0)) && (plume > -2.01)) && (plume < 6.01)) && (metal::abs(((r - 5.14) - (0.38 * plume)) - (0.83 * pulse.z)) < 3.47);
    float advance = ((1.55 * pulse.z) - (0.68 * pulse.x)) + (0.38 * metal::sin((t * 9.0) + pulse.w));
    float pad = (0.64 * (0.48 + pulse.z)) + (0.555 * (1.58 + (2.48 * pulse.z)));
    float dz = (z + 2.94) - advance;
    bool cone = (((((shock && (pulse.x > 0.0)) && (z < 11.61)) && (r > 0.67)) && (r < 10.4)) && (dz > (((0.94 * r) - pad) - 0.22))) && (dz < (((1.32 * r) + pad) + 2.42));
    if ((!(wingHere) && !(wake)) && !(cone)) {
        return 0.0;
    }
    metal::float3 a = metal::float3(p.xy, z - (t * 10.0));
    float _e6 = noise3_((a * 0.53) + metal::float3(pulse.w), noise_tex, repeat_samp);
    float _e7 = noise3_((a * 1.39) + metal::float3(_e6), noise_tex, repeat_samp);
    float _e8 = noise3_((a * 3.81) + metal::float3(_e7), noise_tex, repeat_samp);
    float vapor = (((_e6 - 0.5) * 0.61) + ((_e7 - 0.5) * 0.32)) + ((_e8 - 0.5) * 0.18);
    if (wake || cone) {
        float theta = metal::atan2(yy, p.x + 0.00001);
        float lobe = (0.41 * metal::cos(((theta * 3.0) + pulse.w) + (t * 3.0))) + (0.23 * metal::sin((theta * 7.0) - (t * 3.2)));
        if (cone) {
            float sweep = metal::abs(metal::cos(theta));
            float _e9 = sq(sweep);
            float front = ((-2.94 + advance) + (r * (1.32 - (0.38 * _e9)))) + (lobe * (0.48 + pulse.z));
            float delta = (z - front) + (vapor * (1.58 + (2.48 * pulse.z)));
            float rim = 1.0 - metal::smoothstep(5.6, 8.36, (r + (vapor * 2.5)) + lobe);
            float hole = metal::smoothstep(0.68, 1.68, r);
            float inner = metal::smoothstep(-0.21, 0.38, delta) * (1.0 - metal::smoothstep(0.54, 2.96 + vapor, delta));
            float cut = metal::smoothstep(-0.26, 0.085, (vapor + 0.132) - (pulse.z * (0.4 + (0.19 * metal::sin((6.0 * theta) + z)))));
            float cap = 1.0 - metal::smoothstep(7.4, 11.6, z);
            float _e10 = d;
            d = _e10 + ((((((pulse.x * hole) * rim) * inner) * cut) * cap) * (0.48 + (vapor * 0.93)));
        }
        if (wake) {
            float shell = metal::abs(((((r - 5.14) - (0.38 * plume)) - (0.83 * pulse.z)) - (1.6 * vapor)) - lobe);
            float _e11 = d;
            d = _e11 + (((((pulse.y * metal::smoothstep(-2.0, 1.0, plume)) * (1.0 - metal::smoothstep(1.0, 6.0, plume))) * (1.0 - metal::smoothstep(0.14, 1.93, shell))) * metal::smoothstep(-0.035, 0.29, vapor)) * 0.35);
        }
    }
    if (wingHere) {
        float side = (p.x > 0.0) ? 1.0 : -1.0;
        float phase = ((side * 1.73) + (z * 1.29)) - (t * 5.7);
        float _e12 = g.aero.z;
        float _e13 = g.controls.y;
        float skew = side * metal::clamp((_e12 * 1.4) + (_e13 * 0.17), -0.26, 0.26);
        float q = (chord + (0.035 * metal::sin(phase))) + (vapor * 0.17);
        float span = metal::smoothstep(1.04, 1.97, x) * (1.0 - metal::smoothstep(5.33, 7.73, x + (vapor * 0.84)));
        float fan = metal::smoothstep(-0.067, 0.125, q) * (1.0 - metal::smoothstep(0.22 + (0.19 * _e2), 0.5 + (0.57 * _e2), q));
        float rise = metal::smoothstep(-0.03, 0.35, q);
        float dx = x - (((2.12 + (1.55 * rise)) + (0.38 * q)) + skew);
        float arch = metal::exp((-0.43 * dx) * dx);
        float thickness = 0.14 + ((0.33 + (0.57 * arch)) * _e2);
        float lift = (0.146 + (0.09 * _e2)) + ((rise * _e2) * (0.29 + (0.84 * arch)));
        float center = (lift + (vapor * (0.21 + (0.69 * rise)))) + ((0.092 * metal::sin(phase)) * rise);
        float falloff = 1.0 - metal::smoothstep(0.057, thickness, metal::abs(base - center));
        float fringe = metal::smoothstep(-0.15, 0.17, (((vapor + 0.19) - (0.42 * q)) + (0.17 * arch)) - (0.095 * _e0));
        float striae = 0.5 + (0.5 * metal::cos((((base - lift) * 6.0) + (_e0 * 8.0)) + (vapor * 5.0)));
        float ridge = (1.0 - metal::smoothstep(0.045, 0.36, metal::abs((base - 0.22) - (0.19 * rise)))) * (1.0 - metal::smoothstep(0.07, 0.31, metal::abs(q - 0.1)));
        float _e14 = d;
        d = _e14 + (((_e2 * span) * (1.0 + skew)) * (((fan * falloff) * (((0.12 + (1.51 * fringe)) + vapor) + (0.15 * striae))) + (0.53 * ridge)));
    }
    float _e15 = d;
    return metal::max(0.0, _e15);
}
"""

# 证明所依赖的辅助函数，归一化后须与冻结 190 一致。
SUPPORT = {
    'float sat(\n': 'float sat(\n    float v\n) {\n    return metal::clamp(v, 0.0, 1.0);\n}\n',
    'float sq(\n': 'float sq(\n    float v\n) {\n    return v * v;\n}\n',
    'float noise3_(\n': (
        'float noise3_(\n'
        '    metal::float3 p,\n'
        '    metal::texture2d<float, metal::access::sample> noise_tex,\n'
        '    metal::sampler repeat_samp\n'
        ') {\n'
        '    metal::float3 i = metal::floor(p);\n'
        '    metal::float3 f = metal::fract(p);\n'
        '    metal::float3 a = (f * f) * (metal::float3(3.0) - (2.0 * f));\n'
        '    metal::float2 u = ((i.xy + (metal::float2(37.0, 17.0) * i.z)) + a.xy) + metal::float2(0.5);\n'
        '    metal::float4 _e0 = noise_tex.sample(repeat_samp, u / metal::float2(256.0), metal::level(0.0));\n'
        '    metal::float2 v = _e0.xy;\n'
        '    return metal::mix(v.x, v.y, a.z);\n'
        '}\n'),
}
GUARD = '    if ((!(wingHere) && !(wake)) && !(cone)) {\n        return 0.0;\n    }\n'
ARGS = ('p', 'g', '_e0', 'chord', 'base', 'yy', 'r', 'plume', 'advance', 'wingHere', 'wake', 'cone')
TOKEN = re.compile(r'[A-Za-z_]\w*|\d+\.\d*|\d+|\S')
IDENT = re.compile(r'[A-Za-z_]\w*')


def _sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def normalize(text):
    """_eN 按首次出现重编号，名字的 _N 后缀去掉。"""
    seen = {}

    def renumber(m):
        return seen.setdefault(m.group(0), '_e%d' % len(seen))
    text = re.sub(r'\b_e\d+\b', renumber, text)
    return re.sub(r'\b([A-Za-z]\w*?)_\d+\b', r'\1', text)


def _function(src, head):
    """顶层函数 [起, 止)：Naga 输出的顶层函数以列首 `}` 结束。"""
    key = '\n' + head
    assert src.count(key) == 1, f'expected one {head.strip()!r}, got {src.count(key)}'
    i = src.index(key) + 1
    return i, src.index('\n}\n', i) + 3


def _align(actual, normal):
    """归一化名 -> 实际名，双向一一对应。"""
    a, n = TOKEN.findall(actual), TOKEN.findall(normal)
    assert len(a) == len(n), 'token count differs'
    fwd, back = {}, {}
    for k, (x, y) in enumerate(zip(a, n)):
        if IDENT.fullmatch(y) and (k == 0 or n[k - 1] not in '.:'):   # 成员与 metal:: 名不参与
            assert fwd.setdefault(y, x) == x and back.setdefault(x, y) == y, f'ambiguous name {y}/{x}'
        else:
            assert x == y, f'{x} != {y}'
    return fwd


def _rename(text, name):
    return re.sub(r'(?<![.:])\b[A-Za-z_]\w*', lambda m: name.get(m.group(0), m.group(0)), text)


def _brace(src, at):
    assert src[at] == '{'
    depth = 0
    for k in range(at, len(src)):
        depth += {'{': 1, '}': -1}.get(src[k], 0)
        if depth == 0:
            return k
    raise AssertionError('unbalanced braces')


def _single_use(src):
    """condensate 只在 mist_volume 调用一次，结果只在 `if (d > 0.003) {…}` 块内使用。"""
    assert len(re.findall(r'\bcondensate\(', src)) == 2, 'condensate must be defined once and called once'
    calls = list(re.finditer(
        r'\n( +)float (\w+) = condensate\((\w+), g, noise_tex, repeat_samp\);\n\1if \(\2 > ([0-9.]+)\) \{\n', src))
    assert len(calls) == 1, 'call site shape changed'
    m = calls[0]
    assert float(m.group(4)) == GATE, f'density gate is {m.group(4)}, bounds assume {GATE}'
    i, j = _function(src, 'MistPixel mist_volume(\n')
    assert i < m.start() < j, 'condensate is no longer called from mist_volume'
    close = _brace(src, m.end() - 2)
    for use in re.finditer(r'\b%s\b' % re.escape(m.group(2)), src[i:j]):
        assert m.start() < i + use.start() < close, 'density escapes the gate block'


def _bindings(s):
    return sorted(re.findall(r'\[\[(?:buffer|texture|sampler)\(\d+\)\]\]|^(?:vertex|fragment|kernel) .*$', s, re.M))


def _helper():
    text = (HERE / 'pulse.metal').read_text().rstrip('\n') + '\n\n'
    assert text.count('uint %s(\n' % HELPER) == 1
    return text


def apply(src: str) -> str:
    assert HELPER not in src and LOCAL not in src, 'already applied or helper name taken'
    for head, frozen in SUPPORT.items():
        i, j = _function(src, head)
        assert normalize(src[i:j]) == frozen, f'{head.strip()} changed vs frozen 190'
    _single_use(src)
    i, j = _function(src, 'float condensate(\n')
    cond = src[i:j]
    assert normalize(cond) == FROZEN, 'condensate changed vs frozen 190: re-derive pulse.metal bounds'
    name = _align(cond, FROZEN)
    guard = _rename(GUARD, name)
    assert cond.count(guard) == 1
    w, k, c = name['wingHere'], name['wake'], name['cone']
    call = (f'    uint {LOCAL} = {HELPER}({", ".join(name[a] for a in ARGS)});\n'
            f'    {w} = ({LOCAL} & 1u) != 0u;\n'
            f'    {k} = ({LOCAL} & 2u) != 0u;\n'
            f'    {c} = ({LOCAL} & 4u) != 0u;\n')
    helper = _helper()
    out = src[:i] + helper + cond.replace(guard, call + guard) + src[j:]
    # 只多出 helper 与四行调用，其余逐字不变。
    assert out.replace(helper, '', 1).replace(call, '', 1) == src
    assert out.count(HELPER + '(') == 2 and out.count(LOCAL) == 4
    assert _bindings(out) == _bindings(src), 'bindings or entry points changed'
    assert out.count('tracer.intersect(') == src.count('tracer.intersect(')
    assert len(re.findall(r'\bnoise3_\(', out)) == len(re.findall(r'\bnoise3_\(', src))
    return out


# ---------------------------------------------------------------- 纯 CPU 检查

class Vec:
    __slots__ = ('c',)

    def __init__(self, *c):
        self.c = list(c)

    def __getattr__(self, k):
        pick = [self.c['xyzw'.index(ch)] for ch in k]
        return pick[0] if len(pick) == 1 else Vec(*pick)

    def _zip(self, o, f):
        return Vec(*(f(a, b) for a, b in zip(self.c, o.c))) if isinstance(o, Vec) else Vec(*(f(a, o) for a in self.c))

    def __add__(self, o): return self._zip(o, lambda a, b: a + b)
    def __sub__(self, o): return self._zip(o, lambda a, b: a - b)
    def __mul__(self, o): return self._zip(o, lambda a, b: a * b)
    def __rsub__(self, o): return self._zip(o, lambda a, b: b - a)
    def __neg__(self): return Vec(*(-a for a in self.c))
    __radd__ = __add__
    __rmul__ = __mul__


def _math(f32):
    if f32:
        import numpy as np
        F, sin, cos, exp, atan2, sqrt = np.float32, np.sin, np.cos, np.exp, np.arctan2, np.sqrt
    else:
        F, sin, cos, exp, atan2, sqrt = float, math.sin, math.cos, math.exp, math.atan2, math.sqrt

    def vec(*a):
        c = []
        for x in a:
            c.extend(x.c if isinstance(x, Vec) else [x])
        return Vec(*(F(x) for x in c))

    def clamp(x, lo, hi):
        return F(min(max(x, lo), hi))

    def smoothstep(e0, e1, x):
        t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
        return F(t * t * (3.0 - 2.0 * t))

    class M:
        pass
    for k, f in dict(abs=lambda x: F(abs(x)), max=lambda a, b: F(max(a, b)), min=lambda a, b: F(min(a, b)),
                     clamp=clamp, smoothstep=smoothstep, sin=lambda x: F(sin(x)), cos=lambda x: F(cos(x)),
                     exp=lambda x: F(exp(x)), atan2=lambda y, x: F(atan2(y, x)),
                     length=lambda v: F(sqrt(sum(a * a for a in v.c))),
                     float2=vec, float3=vec, float4=vec).items():
        setattr(M, k, staticmethod(f))
    return M, F


def _expr(e):
    e = re.sub(r'\(([^()?]+)\) \? ([\w.\-]+) : ([\w.\-]+)', r'(\2 if (\1) else \3)', e)
    assert '?' not in e, e
    e = e.replace('metal::', 'M.').replace('&&', ' and ').replace('||', ' or ')
    e = re.sub(r'!(?!=)', ' not ', e)
    e = re.sub(r'\b(\d+)u\b', r'\1', e)
    return e.replace('true', 'True').replace('false', 'False')


def _python(fn):
    """把 Naga 风格的单个 MSL 函数逐行译成 Python（只覆盖本模块用到的语句）。"""
    lines = fn.rstrip('\n').split('\n')
    end = lines.index(') {')
    name = re.match(r'[\w:]+ (\w+)\($', lines[0]).group(1)
    params = [re.search(r'(\w+),?$', ln).group(1) for ln in lines[1:end]]
    out, depth = [f'def {name}({", ".join(params)}):'], 1
    for ln in lines[end + 1:]:
        s, pad = ln.strip(), '    ' * depth
        if s == '}':
            depth -= 1
        elif s == '} else {':
            out += ['    ' * (depth - 1) + 'else:', pad + 'pass']
        elif (m := re.fullmatch(r'if \((.*)\) \{', s)):
            out += [pad + 'if ' + _expr(m.group(1)) + ':', pad + '    pass']
            depth += 1
        elif (m := re.fullmatch(r'(?:const )?(?:float|bool|int|uint|metal::float[234]) (\w+) = (.*);', s)) or \
                (m := re.fullmatch(r'(\w+) = (.*);', s)):
            out.append(pad + m.group(1) + ' = ' + _expr(m.group(2)))
        elif (m := re.fullmatch(r'return (.*);', s)):
            out.append(pad + 'return ' + _expr(m.group(1)))
        else:
            raise ValueError(s)
    assert depth == 0
    return '\n'.join(out)


def _load(src, f32):
    """译出 src 中的 condensate（及 helper，如有），vapor 通过三次相同噪声注入。"""
    M, F = _math(f32)
    env = {'M': M, 'sat': lambda v: M.clamp(v, 0.0, 1.0), 'sq': lambda v: F(v * v)}
    env['noise3_'] = lambda p, tex, samp: env['_tap']
    log = []
    if HELPER in src:
        i, j = _function(src, 'uint %s(\n' % HELPER)
        exec(_python(src[i:j]), env)
        inner = env[HELPER]

        def spy(*a):
            log.append((a[-3:], inner(*a)))
            return log[-1][1]
        env[HELPER] = spy
    i, j = _function(src, 'float condensate(\n')
    exec(_python(src[i:j]), env)
    fn = env['condensate']

    def run(p, g, vapor):
        env['_tap'] = F(0.5 + vapor / 1.11)        # 三次取值相同 -> vapor 恰为目标值
        del log[:]
        return fn(p, g, None, None), list(log)
    return run, M, F


class _G:
    def __init__(self, F, **kw):
        for k, v in kw.items():
            setattr(self, k, Vec(*(F(x) for x in v)))


def _globals(rng, F):
    mode = rng.random()
    shock = mode > 0.25
    px = rng.choice([0.0, rng.uniform(0.0, 1.5)]) if shock else 0.0
    py = rng.choice([0.0, rng.uniform(0.0, 1.5)]) if shock else 0.0
    if shock and px + py <= 0.006:
        px = rng.uniform(0.01, 1.5)
    aero = rng.choice([0.0, rng.uniform(-0.1, 0.02), rng.uniform(0.0, 1.3)])
    return _G(F, pulse=(px, py, rng.uniform(-0.8, 2.0), rng.uniform(-10.0, 60.0)),
              aero=(aero, rng.uniform(-0.5, 0.5), rng.uniform(-0.3, 0.3), 0.0),
              eye=(0.0, 0.0, 0.0, rng.choice([rng.uniform(0.0, 60.0), rng.uniform(0.0, 4000.0)])),
              engine=(0.0, 0.0, 0.0, rng.uniform(-1.0, 1.0)),
              controls=(0.0, rng.uniform(-1.2, 1.2), 0.0, 0.0))


def _point(rng, F):
    box = rng.random()
    if box < 0.45:                                    # 翼面盒
        lo, hi = (-8.51, -2.79, -5.65), (8.51, 3.17, 5.86)
    else:                                             # 激波大盒
        lo, hi = (-10.0, -8.5, -6.3), (10.0, 8.5, 15.0)
    return Vec(*(F(rng.uniform(a, b)) for a, b in zip(lo, hi)))


SWEEP = [x * 0.555 / 15.0 for x in range(-15, 16)]


def _search(base, out, n, f32, seed):
    """逐点：清支须与原值逐位相同；整点跳过须原密度在全部 vapor 下都不过 0.003 门。"""
    rng = random.Random(seed)
    old, M, F = _load(base, f32)
    new, _, _ = _load(out, f32)
    # gated: 原版门控已返回（不取噪声）；noisy: 原版会取三次噪声，其中 quiet 为本模块跳过。
    stats = dict(points=0, gated=0, noisy=0, quiet=0, trimmed=0, kept=0, worst_quiet=0.0)
    for _ in range(n):
        g, p = _globals(rng, F), _point(rng, F)
        stats['points'] += 1
        _, log = new(p, g, 0.0)
        flags, keep = log[0] if log else ((False,) * 3, 0)
        before = sum(b << s for s, b in enumerate(flags))
        if before == 0:
            stats['gated'] += 1                       # 路径与原版相同
            continue
        stats['noisy'] += 1
        if keep == before:
            stats['kept'] += 1
            continue
        assert keep & ~before == 0, 'helper may only clear branches'
        stats['quiet' if keep == 0 else 'trimmed'] += 1
        for v in SWEEP + [rng.uniform(-0.555, 0.555) for _ in range(6)]:
            d0, _ = old(p, g, v)
            d1, _ = new(p, g, v)
            if keep == 0:
                assert d1 == 0.0 and not (d0 > GATE), (p.c, vars(g), v, d0)
                stats['worst_quiet'] = max(stats['worst_quiet'], float(d0))
            else:
                assert d1 == d0, (p.c, vars(g), v, d0, d1, keep, before)
    return stats


def _mutate(src):
    """模拟暮光 Dev：全局重编号、局部名加后缀、前插新函数、改 mist_volume 收尾光照。"""
    s = re.sub(r'\b_e(\d+)\b', lambda m: '_e%d' % (int(m.group(1)) + 7), src)
    i, j = _function(s, 'float condensate(\n')
    cond = s[i:j]
    for word in ('chord', 'wingHere', 'wake', 'cone', 'advance', 'plume_1', 'yy', 'base_3', 'r_9', 'p_43'):
        cond = re.sub(r'\b%s\b' % word, re.sub(r'_\d+$', '', word) + '_8', cond)
    s = s[:i] + 'float twilight_glow(\n    float v_99\n) {\n    return v_99;\n}\n\n' + cond + s[j:]
    old = 'NIGHT_CLOUD * (0.85 + (0.45 * '
    assert s.count(old) >= 1
    return s.replace(old, 'NIGHT_CLOUD * (0.9 + (0.4 * ')


def _expect_fail(fn, why):
    try:
        fn()
    except AssertionError:
        return why + ': rejected'
    raise SystemExit(why + ': NOT rejected')


def test(base_path):
    base = Path(base_path).read_text()
    log = [f'base {base_path}', f'base sha256 {_sha(base)}']
    out = apply(base)
    log.append(f'out sha256 {_sha(out)}  (+{len(out) - len(base)} bytes)')
    _python(out[slice(*_function(out, 'uint %s(\n' % HELPER))])
    # 暮光式改动后仍能匹配，插入处引用新名字。
    twin = _mutate(base)
    tout = apply(twin)
    assert 'skyarc_pulse_keep(p_8, g, _e22, chord_8, base_8, yy_8, r_8, plume_8, advance_8, wingHere_8, wake_8, cone_8)' in tout
    assert 'NIGHT_CLOUD * (0.9 + (0.4 * ' in tout
    log.append('twilight-style renumber/rename/new function/epilogue change: matched, args renamed')
    # 反例：公式、调用或门变化必须拒绝。
    i, j = _function(base, 'float condensate(\n')
    cond = base[i:j]
    log.append(_expect_fail(lambda: apply(out), 'apply twice'))
    log.append(_expect_fail(lambda: apply(base[:i] + cond.replace('8.36', '8.4') + base[j:]), 'rim constant changed'))
    log.append(_expect_fail(lambda: apply(base[:i] + cond.replace('* 0.18)', '* 0.28)') + base[j:]), 'vapor octave changed'))
    log.append(_expect_fail(lambda: apply(base.replace('> 0.003) {', '> 0.002) {', 1)), 'density gate changed'))
    k = base.index('MistPixel mist_volume(\n')
    second = base[:k] + base[k:].replace('    bool _e145 = at_night(g);\n',
                                         '    bool _e145 = at_night(g);\n    float _e999 = condensate(eye_4, g, noise_tex, repeat_samp);\n', 1)
    log.append(_expect_fail(lambda: apply(second), 'second condensate call'))
    leak = base.replace('            metal::float3 _e240 = p_44;\n', '            metal::float3 _e240 = p_44 * _e152;\n', 1)
    log.append(_expect_fail(lambda: apply(leak), 'density used outside gate block'))
    log.append(_expect_fail(lambda: apply(base.replace('    return v_13 * v_13;', '    return v_13 * metal::abs(v_13);')), 'sq changed'))
    # 主机侧前提：噪声纹理为 RG8Unorm（只读检查）。
    inputs = HERE.parents[2] / 'graphics/src/apple/inputs.rs'
    if inputs.exists():
        ok = re.search(r'upload\(d, "noise", \[n, n\], MTLPixelFormat::RG8Unorm', inputs.read_text())
        assert ok, 'Apple noise texture is no longer RG8Unorm: |vapor| <= .555 unproven'
        log.append('host noise texture RG8Unorm (graphics/src/apple/inputs.rs)')
    # CPU 反例搜索：双精度大样本 + float32 小样本。
    for label, n, f32, seed in (('f64', 60000, False, 20), ('f32', 6000, True, 21)):
        if f32:
            try:
                import numpy  # noqa: F401  float32 逐运算舍入
            except ImportError:
                log.append('f32 search skipped: numpy unavailable')
                continue
        st = _search(base, out, n, f32, seed)
        log.append(f'{label} search {st}')
    return log


def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--test':
        for line in test(sys.argv[2]):
            print(line)
        print('PASS')
        return
    if len(sys.argv) != 3:
        sys.exit('usage: pulse.py BASE.metal OUT.metal | pulse.py --test BASE.metal')
    src = Path(sys.argv[1]).read_text()
    out = apply(src)
    Path(sys.argv[2]).write_text(out)
    print(_sha(src), sys.argv[1], sep='  ')
    print(_sha(out), sys.argv[2], sep='  ')


if __name__ == '__main__':
    main()
