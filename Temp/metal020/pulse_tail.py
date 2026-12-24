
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
    for x, y in zip(a, n):
        if IDENT.fullmatch(y):
            assert fwd.setdefault(y, x) == x and back.setdefault(x, y) == y, f'ambiguous name {y}/{x}'
        else:
            assert x == y
    return fwd


def _rename(text, name):
    return IDENT.sub(lambda m: name.get(m.group(0), m.group(0)), text)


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
    stats = dict(points=0, reached=0, quiet=0, trimmed=0, kept=0, worst_quiet=0.0)
    for _ in range(n):
        g, p = _globals(rng, F), _point(rng, F)
        stats['points'] += 1
        _, log = new(p, g, 0.0)
        if not log:
            continue                                  # 门控前已返回，路径与原版相同
        stats['reached'] += 1
        flags, keep = log[0]
        before = sum(b << s for s, b in enumerate(flags))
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
    for word in ('chord', 'wingHere', 'wake', 'cone', 'advance', 'plume', 'yy', 'base_3', 'r_9', 'p_43'):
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
    assert _python(_function(out, 'float condensate(\n') and out[slice(*_function(out, 'float condensate(\n'))])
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
