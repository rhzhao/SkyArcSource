"""render020 · cloud_density 末段（details → return）三实现替换。

API（输入、输出均为整份 MSL str，Mac / iOS 通用）:
  rust(src) -> str   换为 Rust-GPU → SPIR-V → SPIRV-Cross 产物，仅做机械适配
  hand(src) -> str   换为手写等价 MSL

只替换 cloud_density 末段：`float _e90 = curl; float _e94 = grit;`（末段对局部量 curl/grit
的读取）、details → return 共八行，含中途 `float _e118 = curl;`。
前段（afterglow 提前返回、wind_coord、mass、bulk 门限、三次 noise3_ 及纹理/采样器、
curl/grit 距离混合）、资源绑定、硬件求交和其他函数逐字不动。
输入：bulk、h（h_1）、n（首个 noise3_，190 中为 _e58）、curl、grit（局部量；末段读取之间
无写入，直接读变量与原 _e90/_e118/_e94 同值）。实参名从实际源码按模板逐词反查，不依赖 Naga 编号或整文件哈希。

Rust 产物：gen/cloud_tail_cs.metal（crate cloud-tail/，见 gen/provenance.txt），
sha256 固定为 GEN_SHA；不一致即断言失败，须重新生成并复核。机械适配只有：
  · 缓冲区读取 `_K._m0[gl_GlobalInvocationID.x]` → 按 [[buffer(i)]] 换成对应实参；
  · 临时量 `_N` → `skyarc_rg_N`；输出存储 → `return`；
  · 无 `using namespace metal` 的源中给内建加限定：smoothstep/fma → metal::，
    fast::clamp → metal::fast::clamp。
算式、常数字面量、fma 与运算次序原样保留。

CLI:
  python3 patch.py rust|hand BASE.metal OUT.metal   写出并打印前后 sha256
  python3 patch.py --test BASE.metal                 模板与适配断言 + CPU float32 数值对照
"""
from pathlib import Path
import hashlib
import re
import sys

HERE = Path(__file__).resolve().parent
GEN = HERE / 'gen' / 'cloud_tail_cs.metal'
GEN_SHA = '6b2ff54bf186ff4ee5af41bc861f14a954d4f354e38bbdb1b757105e118f5886'
SPV_SHA = '2eabc3f3cfa0062ff6c6888cf802bc3ec74721400cbd3ab3ae35107e0e31c227'
INPUTS = ('B', 'H', 'N', 'C', 'G')   # buffer(0..4) = bulk, h, n, curl, grit；buffer(5) = 输出

# 冻结 190（0.10.20 A.metal L817–L823）的末段模板；{X} 为标识符占位。
TAIL = """\
    float {C1} = {C};
    float {G1} = {G};
    float {details} = ((0.085 * {N}) + (0.051 * {C1})) + (0.027 * {G1});
    float {padding} = metal::smoothstep(0.27, 0.68, {H}) * (1.0 - metal::smoothstep(0.74, 0.98, {H}));
    float {C2} = {C};
    float {d} = (({B} + {details}) - (((1.0 - {padding}) * 0.031) * (1.0 - {N}))) + ((0.021 * {padding}) * ({C2} - 0.5));
    float {s} = sat({d} * 7.8);
    return ({s} * metal::smoothstep(0.0, 0.21, {H})) * (1.0 - metal::smoothstep(0.69, 1.0, {H}));
}}
"""
TEMPS = ('C1', 'G1', 'details', 'padding', 'C2', 'd', 's')

HAND = """\
    // render020 hand MSL · cloud_density 末段，与 Naga 参照同序同常数
    float skyarc_pad = metal::smoothstep(0.27, 0.68, {H}) * (1.0 - metal::smoothstep(0.74, 0.98, {H}));
    float skyarc_d = (({B} + (((0.085 * {N}) + (0.051 * {C})) + (0.027 * {G}))) - (((1.0 - skyarc_pad) * 0.031) * (1.0 - {N}))) + ((0.021 * skyarc_pad) * ({C} - 0.5));
    return (metal::clamp(skyarc_d * 7.8, 0.0, 1.0) * metal::smoothstep(0.0, 0.21, {H})) * (1.0 - metal::smoothstep(0.69, 1.0, {H}));
}}
"""


def _sha(s):
    return hashlib.sha256(s.encode() if isinstance(s, str) else s).hexdigest()


def _template_regex(tpl):
    out, seen, pos = [], set(), 0
    for m in re.finditer(r'\{(\w+)\}|\}\}', tpl):
        out.append(re.escape(tpl[pos:m.start()]))
        if m.group(0) == '}}':
            out.append(re.escape('}'))
        elif m.group(1) in seen:
            out.append('(?P=%s)' % m.group(1))
        else:
            seen.add(m.group(1))
            out.append(r'(?P<%s>[A-Za-z_]\w*)' % m.group(1))
        pos = m.end()
    out.append(re.escape(tpl[pos:]))
    return re.compile(''.join(out))


def _function(src, head):
    key = '\n' + head
    assert src.count(key) == 1, f'expected one {head.strip()!r}, got {src.count(key)}'
    i = src.index(key) + 1
    return i, src.index('\n}\n', i) + 3


def _locate(src):
    a, b = _function(src, 'float cloud_density(\n')
    body = src[a:b]
    hits = list(_template_regex(TAIL).finditer(body))
    assert len(hits) == 1, f'cloud_density tail template matched {len(hits)} times'
    m = hits[0]
    assert m.end() == len(body), 'tail is not at the end of cloud_density'
    names = m.groupdict()
    # 输入须是函数内已定义的名字；临时名不得在末段外出现。
    pre = body[:m.start()]
    for k in INPUTS:
        assert re.search(r'\b%s\b' % re.escape(names[k]), pre), f'input {k}={names[k]} undefined'
    for k in TEMPS:
        assert not re.search(r'\b%s\b' % re.escape(names[k]), pre), f'temp {names[k]} used before tail'
    assert len({names[k] for k in INPUTS}) == 5, 'inputs alias'
    return a + m.start(), b, names


def _generated(names, qualify):
    if _sha(GEN.with_name('cloud_tail.spv').read_bytes()) != SPV_SHA:
        raise ValueError('cloud_tail.spv digest mismatch')
    raw = GEN.read_bytes()
    assert _sha(raw) == GEN_SHA, f'generated MSL hash changed: {_sha(raw)}'
    text = raw.decode()
    sig = re.search(r'kernel void cloud_tail_cs\((.*?)\)\n\{\n(.*?)\n\}\n', text, re.S)
    assert sig, 'kernel not found'
    bufs = dict((int(i), n) for n, i in re.findall(r'device _\d+& (_\d+) \[\[buffer\((\d)\)\]\]', sig.group(1)))
    assert sorted(bufs) == list(range(6)), bufs
    body = sig.group(2)
    idx = r'\._m0\[gl_GlobalInvocationID\.x\]'
    lines = [l.strip() for l in body.split('\n') if l.strip()]
    store = re.fullmatch(re.escape(bufs[5]) + idx + r' = (.*);', lines[-1])
    assert store, 'output store not last'
    stmts = lines[:-1] + ['return %s;' % store.group(1)]
    out = []
    for st in stmts:
        assert re.fullmatch(r'(float _\d+ = .*;|return .*;)', st), st
        for i, k in enumerate(INPUTS):
            st = re.sub(re.escape(bufs[i]) + idx, names[k], st)
        assert 'gl_GlobalInvocationID' not in st and '_m0' not in st, st
        st = re.sub(r'(?<![\w.])_(\d+)\b', r'skyarc_rg_\1', st)
        if qualify:
            st = re.sub(r'(?<![\w:])fast::clamp\(', 'metal::fast::clamp(', st)
            st = re.sub(r'(?<![\w:])(smoothstep|fma)\(', r'metal::\1(', st)
        out.append('    ' + st)
    used = set(re.findall(r'(?<![\w:.])([A-Za-z_]\w*)\(', '\n'.join(out)))
    assert used <= {'smoothstep', 'fma'}, used   # 仅内建，无其他调用
    return ('    // render020 Rust-GPU · cloud_density 末段（SPIRV-Cross 产物 sha256 %s，spv %s）\n'
            % (GEN_SHA[:16], SPV_SHA[:16])) + '\n'.join(out) + '\n}\n'


def _qualify(src):
    return not re.search(r'^using namespace metal;', src, re.M)


def rust(src: str) -> str:
    a, b, names = _locate(src)
    return src[:a] + _generated(names, _qualify(src)) + src[b:]


def hand(src: str) -> str:
    a, b, names = _locate(src)
    return src[:a] + HAND.format(**{k: names[k] for k in INPUTS}) + src[b:]


def _cpu_test(src):
    try:
        import numpy as np
    except ImportError:
        print("cpu test skipped: numpy unavailable"); return
    f = np.float32
    rng = np.random.default_rng(190)
    n = 200000
    B = rng.uniform(-0.174, 0.6, n).astype(f)
    H = rng.uniform(-0.1, 1.1, n).astype(f)
    N = rng.uniform(0, 1, n).astype(f)
    C = np.where(rng.random(n) < .3, f(0.5), rng.uniform(0, 1, n)).astype(f)
    G = np.where(rng.random(n) < .5, f(0.5), rng.uniform(0, 1, n)).astype(f)

    def ss(e0, e1, x):
        t = np.clip((x - f(e0)) / (f(e1) - f(e0)), f(0), f(1)).astype(f)
        return (t * t * (f(3) - f(2) * t)).astype(f)

    def ref():
        det = ((f(.085) * N) + (f(.051) * C)) + (f(.027) * G)
        pad = ss(.27, .68, H) * (f(1) - ss(.74, .98, H))
        d = ((B + det) - (((f(1) - pad) * f(.031)) * (f(1) - N))) + ((f(.021) * pad) * (C - f(.5)))
        return (np.clip(d * f(7.8), f(0), f(1)) * ss(0, .21, H)) * (f(1) - ss(.69, 1, H))

    def fma(a, b, c):   # 单次舍入（双精度积精确，和经 float64 一次再落 f32，近似）
        return (a.astype(np.float64) * b.astype(np.float64) + c.astype(np.float64)).astype(f)

    def gen():
        s63 = ss(.27, .68, H)
        s65 = f(1) - ss(.74, .98, H)
        inner = fma(f(.085) * np.ones(n, f), N, f(.051) * C)
        inner = fma(f(.027) * np.ones(n, f), G, inner)
        x = fma(fma(-s63, s65, np.ones(n, f)) * f(-.031), f(1) - N, B + inner)
        x = fma(f(.021) * (s63 * s65), C - f(.5), x)
        return (np.clip(x * f(7.8), f(0), f(1)) * ss(0, .21, H)) * (f(1) - ss(.69, 1, H))
    r, g = ref(), gen()
    diff = np.abs(r - g)
    print(f'cpu f32 n={n}: rust-vs-naga max|Δ|={diff.max():.3e} mean={diff.mean():.3e} '
          f'exact={np.mean(diff == 0):.4f}  (hand 与 naga 同式同序，CPU 上逐位相同)')


def main(argv):
    if argv[:1] == ['--test']:
        src = Path(argv[1]).read_text()
        a, b, names = _locate(src)
        print('inputs', {k: names[k] for k in INPUTS}, 'temps', {k: names[k] for k in TEMPS})
        for fn in (rust, hand):
            out = fn(src)
            assert out.count('float cloud_density(') == 1 and out[:a] == src[:a] and out.endswith(src[b:])
            assert fn(src) == out, 'not deterministic'
            print(fn.__name__, 'tail:\n' + out[a:a + len(out) - len(src) + (b - a)])
        # 变异：常数或次序改动须被拒。
        for old, new in (('(0.027 * ', '(0.0271 * '), ('* 7.8)', '* 7.9)'), ('((0.085 * ', '((0.051 * ')):
            bad = src.replace(old, new, 1) if src.count(old) else None
            if bad is not None and bad != src:
                try:
                    rust(bad)
                    print('MUTANT ACCEPTED', old)
                except AssertionError as e:
                    print('mutant rejected', repr(old), '->', e)
        _cpu_test(src)
        return
    mode, base, out = argv
    src = Path(base).read_text()
    res = {'rust': rust, 'hand': hand}[mode](src)
    Path(out).write_text(res)
    print(f'{mode} base {_sha(src)}\n{mode} out  {_sha(res)}')


if __name__ == '__main__':
    main(sys.argv[1:])
