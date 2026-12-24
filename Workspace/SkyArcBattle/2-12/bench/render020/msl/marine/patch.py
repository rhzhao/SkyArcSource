"""render020 · 手写 MSL 乙第二轮专项 · marine：海面光追反射与云体积积分的整份 MSL 替换。

冻结候选 /Volumes/SkyArcStorage/Diagnostics/0.10.20/metal/ship/variants/D.metal（Build 190，
sha256 794bfae9…6dd00c，D = at_night/period_has 两常量 false）。接口：输入整份 MSL 文本，输出整份文本。

  water(src) -> str   sea_fs 中 3900 m 光追反射段至函数末尾 → water.metal
  sky(src)   -> str   density_color + volume → sky.metal（cloud_density / mass / wind_coord 原文保留）

两处改动区段不相交，任意先后叠加结果相同。手写源与本脚本同目录，按 __file__ 定位。
断言：原段逐字 sha256；段外字节不变；全部入口签名与 [[buffer/texture/sampler(n)]] 绑定不变；
tracer.intersect、scene_ray 调用点与实参不变；at_night / period_has 函数体不变（不碰 D 两常量）；
含纹理采样或求交的调用在替换段内先后与次数不变（noise3_ 逐个坐标式对照）；新增标识符不与源冲突。
不编译、不调 GPU、不写任何文件（除非 CLI 显式给出输出路径）。

CLI:
  python3 patch.py --test [BASE.metal ...]          注入自测（默认 D.metal，另测 A.metal 若在）
  python3 patch.py water|sky|both BASE.metal OUT    写出替换结果并打印前后 sha256
"""
from hashlib import sha256
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
VARIANTS = Path('/Volumes/SkyArcStorage/Diagnostics/0.10.20/metal/ship/variants')
D_SHA = '794bfae9f34021a560076b05aa64f388bd1721aa3be2ca1af53b02beb46dd00c'

WATER_BEGIN = '    float _e1043 = g.optics.x;\n    if ((_e1043 > 0.5) && (dist_16 < 3900.0)) {\n'
SKY_BEGIN = 'metal::float3 density_color(\n'
SKY_END = 'metal::float4 sky_lookup(\n'
# 固定的原段哈希（D.metal 与 A.metal 这两段逐字相同；python3 patch.py --pin 复核）。
WATER_SHA = '7962828bc5125148cd194517a504d9cb97926ca102cf80d9f7ff32277fa6e644'   # 3508 B
SKY_SHA = '7b60c7f69eabf25d575394c99b0f8b53eb47c107ae897e72835b372c2ed49204'     # 6489 B

SCENE_RAY_CALL = ('scene_ray((_e1067.xyz + s_9.p) + metal::float3(0.0, 0.035, 0.0), rayRT, dist_16 * 0.001, '
                  'dist_16, true, g, noise_tex, repeat_samp, height_tex, twilight_map, vehicleColors, '
                  'nativeVehicle, nativeScene, surfaceColors, nativeRelief, ridge_mask, _buffer_sizes)')
SCENE_RAY_ARGS_NEW = SCENE_RAY_CALL.replace('_e1067.xyz', 'g.origin.xyz')

NEW_NAMES_WATER = ('litRT', 'wrvRT', 'glareRT', 'mirrorRT', 'normalRT', 'specRT', 'tintRT', 'fadeRT',
                   'hitRT', 'foggedRT', 'ray_15b', 'dusk_1', 'marine_1', 'farTone')
NEW_NAMES_SKY = ('Sky020Ray', 'sky020_ray', 'sky020_wind', 'sky020_density', 'sky020_shade')


def _sha(text: str) -> str:
    return sha256(text.encode()).hexdigest()


def _function_span(src: str, head: str) -> tuple[int, int]:
    """顶层函数 head（含 '(\\n'）的 [起点, 终点)，终点含结尾 '}\\n'。"""
    key = '\n' + head
    assert src.count(key) == 1, (head, src.count(key))
    a = src.index(key) + 1
    return a, src.index('\n}\n', a) + 3


def _entry_signatures(src: str) -> list[str]:
    return [m.group(0) for m in re.finditer(r'^(?:vertex|fragment|kernel) [^\n]*\(\n(?:.*\n)*?\) \{\n', src, re.M)]


def _bindings(src: str) -> list[str]:
    return re.findall(r'\[\[(?:buffer|texture|sampler)\(\d+\)\]\]', src)


def _protected(src: str) -> dict:
    """不得被任何替换改动的部分：D 两常量、入口签名与绑定、求交入口。"""
    out = {}
    for head in ('bool at_night(\n', 'bool period_has(\n', 'Bounce scene_ray(\n', 'float cloud_density(\n',
                 'float mass(\n', 'metal::float3 wind_coord(\n', 'float field(\n',
                 'float water_reflection_visibility(\n', 'metal::float3 fog(\n'):
        a, b = _function_span(src, head)
        out[head] = src[a:b]
    out['entries'] = _entry_signatures(src)
    out['bindings'] = _bindings(src)
    out['intersect'] = src.count('tracer.intersect(')
    out['volatile'] = src.count('#define LOOP_IS_BOUNDED')
    return out


def _code(text: str) -> str:
    """去掉 // 注释，只看代码。"""
    return re.sub(r'//[^\n]*', '', text)


def _calls(text: str, names: tuple[str, ...]) -> list[str]:
    return [m.group(1) for m in re.finditer(r'(?<![\w.:])(%s)\(' % '|'.join(names), _code(text))]


def _depth(text: str) -> tuple:
    """每种括号的 (最低深度, 末深度)；替换段须与原段一致（water 段两者都以 sea_fs 的 '}' 收尾）。"""
    out = []
    for o, c in ('()', '{}', '[]'):
        depth = low = 0
        for ch in text:
            depth += (ch == o) - (ch == c)
            low = min(low, depth)
        out.append((low, depth))
    return tuple(out)


def _balanced(text: str) -> None:
    assert _depth(text) == ((0, 0), (0, 0), (0, 0)), ('unbalanced', _depth(text))


def _fresh(src: str, names: tuple[str, ...]) -> None:
    for n in names:
        assert not re.search(r'\b%s\b' % re.escape(n), src), ('name clash', n)


def _splice(src: str, a: int, b: int, body: str) -> str:
    out = src[:a] + body + src[b:]
    assert out[:a] == src[:a] and out[a + len(body):] == src[b:]
    return out


# ---------------------------------------------------------------- water

WATER_ORDER = ('scene_ray', 'fog', 'tonemap', 'twilight_distance', 'marine_scatter')


def _water_span(src: str) -> tuple[int, int]:
    sa, sb = _function_span(src, 'fragment sea_fsOutput sea_fs(\n')
    assert src.count(WATER_BEGIN) == 1, src.count(WATER_BEGIN)
    a = src.index(WATER_BEGIN)
    assert sa < a < sb, 'water block outside sea_fs'
    return a, sb


WATER_LOCALS = ('v_39', 'dist_16', 'delta_5', 'chop', 'specular', 'mirrorTint', 'exposure_5', 'body', 'whitecap',
                'foam', 'c_2', 'coverage', 'value', 'reflection', 'blocked', 'shine', 'fres', '_e252', 's_9')
WATER_PARAMS = ('g', 'noise_tex', 'repeat_samp', 'height_tex', 'twilight_map', 'vehicleColors', 'nativeVehicle',
                'nativeScene', 'surfaceColors', 'nativeRelief', 'ridge_mask', 'sky_volume', '_buffer_sizes')


def _water_scope(src: str, a: int, body: str) -> None:
    """water.metal 读到的 sea_fs 局部量须在替换段之前、于函数顶层（4 空格缩进）声明；参数须在签名里。"""
    sa, _ = _function_span(src, 'fragment sea_fsOutput sea_fs(\n')
    prefix = src[sa:a]
    sig = prefix[:prefix.index(') {\n')]
    for name in WATER_LOCALS:
        assert re.search(r'^    (?:const )?[\w:<>]+ %s(?: = |;)' % re.escape(name), prefix, re.M), ('local', name)
    for name in WATER_PARAMS:
        assert re.search(r'\b%s \[\[' % re.escape(name), sig), ('param', name)
    code = _code(body)
    declared = set(re.findall(r'(?:const )?(?:metal::)?(?:float[234]?|bool|Bounce) (\w+) = ', code)) | {'elevation', 'near_sea', 'ext', 'cap'}
    used = set(re.findall(r'(?<![\w.:])([A-Za-z_]\w*)\b(?!\s*\()', code))
    known = declared | set(WATER_LOCALS) | set(WATER_PARAMS) | {
        'const', 'float', 'bool', 'if', 'return', 'true', 'metal', 'float2', 'float3', 'float4', 'Bounce',
        'PERIOD_LIT_WATER', 'sea_fsOutput', 'xyz', 'xz', 'x', 'y', 'z', 'w', 'rgb', 'weight', 'p'}
    assert used <= known, ('unknown identifiers in water.metal', sorted(used - known))


def water(src: str) -> str:
    """sea_fs：光追反射段与尾段换为 water.metal。scene_ray 与其余共享函数不动。"""
    before = _protected(src)
    a, b = _water_span(src)
    original = src[a:b]
    assert _sha(original) == WATER_SHA, ('water baseline drift', _sha(original))
    body = (HERE / 'water.metal').read_text()
    _water_scope(src, a, body)
    _fresh(src, NEW_NAMES_WATER)
    assert _depth(_code(body)) == _depth(original) == ((0, 0), (-1, -1), (0, 0)), (_depth(body), _depth(original))
    assert body.endswith('\n}\n') and body.count('\n}\n') == 1
    assert original.count(SCENE_RAY_CALL) == 1 and body.count(SCENE_RAY_ARGS_NEW) == 1
    assert '.sample(' not in body and '.read(' not in body and 'intersect(' not in body
    assert _calls(body, WATER_ORDER) == _calls(original, WATER_ORDER), (_calls(body, WATER_ORDER), _calls(original, WATER_ORDER))
    # 唯一允许的调用数差：period_has 2→1（同一判定只问一次），water_reflection_visibility 1→0（按原式内联，
    # 其内两次 sat 随之进入本段，sat 2→4）。
    for name, (old, new) in {'period_has': (2, 1), 'water_reflection_visibility': (1, 0), 'afterglow': (1, 1),
                             'sat': (2, 4), 'scene_ray': (1, 1)}.items():
        assert len(_calls(original, (name,))) == old, (name, 'base')
        assert len(_calls(body, (name,))) == new, (name, 'new', len(_calls(body, (name,))))
    for const in ('3900.0', '2350.0', '0.035', '0.001', '23500.0', '34500.0', '0.00144', '0.046', '0.24',
                  '0.77, 0.88, 0.94', '62.0, 240.0', '0.44', '0.16', '0.042', '0.91', '3.8', '0.967, 0.999',
                  '0.062, 0.19', '0.18, 0.84', '0.163', '0.72', '0.75'):
        assert const in body and const in original, const
    out = _splice(src, a, b, body)
    assert _protected(out) == before, 'protected region changed'
    return out


# ---------------------------------------------------------------- sky

def _sky_span(src: str) -> tuple[int, int]:
    assert src.count(SKY_BEGIN) == 1 and src.count(SKY_END) == 1
    a = src.index(SKY_BEGIN)
    b = src.index(SKY_END)
    assert a < b
    return a, b


def _volume_header(text: str) -> str:
    a, _ = _function_span('\n' + text if not text.startswith('\n') else text, 'metal::float4 volume(\n')
    t = '\n' + text if not text.startswith('\n') else text
    return t[a:t.index(') {\n', a) + 4]


def _taps(text: str, alias: dict) -> list[str]:
    """按出现次序取每个 noise3_(...) 的坐标实参（括号配对，任意嵌套），并按 alias 归一变量名。"""
    out = []
    code = _code(text)
    for m in re.finditer(r'(?<![\w.:])noise3_\(', code):
        i, depth = m.end(), 1
        while depth:
            depth += (code[i] == '(') - (code[i] == ')')
            i += 1
        args = code[m.end():i - 1]
        assert args.endswith(', noise_tex, repeat_samp'), args
        arg = args[:-len(', noise_tex, repeat_samp')]
        for old, new in alias.items():
            arg = re.sub(r'(?<![\w.])%s\b' % re.escape(old), new, arg)
        out.append(re.sub(r'\s+', '', arg))
    return out


def _sky_tap_order(src: str, body: str) -> None:
    """noise3_ 坐标式按出现次序逐个对照：密度（mass 展开 + swirl/curl/grit）与着色（近/远各 3）。"""
    ca, cb = _function_span(src, 'float cloud_density(\n')
    dens_base = src[ca:cb]
    ma, mb = _function_span(src, 'float mass(\n')
    mass_taps = _taps(src[ma:mb], {'q_4': 'q'})
    assert mass_taps == ['q', 'q*2.16', 'q*4.48'], mass_taps
    base = _taps(dens_base, {'_e11': 'q', '_e58': 'swirl', '_e79': 'curl'})
    mine_d = body[body.index('float sky020_density('):body.index('metal::float3 sky020_shade(')]
    mine = _taps(mine_d, {'k.swirl_y': 'SWIRL_Y'})
    base = [t.replace('_e52?0.0:(-(_e47)*0.009)', 'SWIRL_Y') for t in base]
    assert mine_d.count('mass(q, noise_tex, repeat_samp)') == 1 and dens_base.count('mass(_e11, noise_tex, repeat_samp)') == 1
    assert base == mine, ('density taps', base, mine)
    da, db = _function_span(src, 'metal::float3 density_color(\n')
    shade_base = _taps(src[da:db], {'_e47': 'qn', '_e55': 'qf'})
    mine_s = body[body.index('metal::float3 sky020_shade('):body.index('metal::float4 volume(')]
    shade_mine = _taps(mine_s, {})
    assert shade_base == shade_mine == ['qn', 'qn*2.16', 'qn*4.48', 'qf', 'qf*2.16', 'qf*4.48'], (shade_base, shade_mine)
    # 采样触发条件一一对应（同门限、同先后）。
    for gate_base, gate_mine in (('if (bulk < -0.174)', 'if (bulk < -0.174)'), ('if (ds < 360.0)', 'if (ds < 360.0)'),
                                 ('if (ds < 172.0)', 'if (ds < 172.0)')):
        assert dens_base.count(gate_base) == 1 and mine_d.count(gate_mine) == 1, gate_base
    for gate_base, gate_mine in (('if (ds_1 < 205.0)', 'if (ds_1 < 205.0)'),
                                 ('if ((_e112 < 0.5) && (ds_1 < 520.0))', 'if (k.full_far && (ds_1 < 520.0))')):
        assert src[da:db].count(gate_base) == 1 and mine_s.count(gate_mine) == 1, gate_base
    assert "k.full_far = g.origin.w < 0.5;" in body
    # 循环内样本门限与退出。
    sa, sb = _sky_span(src)
    for tok_base, tok_mine in (('if (_e85 > 0.0005)', 'if (den > 0.0005)'), ('if (_e115 < 0.009)', 'if (trans < 0.009)'),
                               ('(b_5 - _e92)) * 0.00425', 'ds) * 0.00425'),
                               ('smoothstep(3700.0, 23800.0, t_7) * 0.91',) * 2,
                               ('smoothstep(1800.0, 6200.0, span.y - span.x)',) * 2,
                               ('u_5 * (0.18 + (u_5 * 0.82))',) * 2, ('t0_ - 0.38) / (budget - 0.38)',) * 2,
                               ('static_cast<float>(_e53) / n_1, budget)', 'static_cast<float>(i_7) / n_1, budget)'),
                               ('metal::mix(_e79, b_5, seed)', 'metal::mix(a_5, b_5, seed)'),
                               ('static_cast<int>(metal::ceil(n_1 * budget))',) * 2):
        assert src[sa:sb].count(tok_base) == 1 and _code(body).count(tok_mine) == 1, (tok_base, tok_mine)


def sky(src: str) -> str:
    """云体积：density_color + volume 换为 sky.metal；volume 签名与三处调用不变。"""
    before = _protected(src)
    a, b = _sky_span(src)
    original = src[a:b]
    assert _sha(original) == SKY_SHA, ('sky baseline drift', _sha(original))
    body = (HERE / 'sky.metal').read_text().rstrip('\n') + '\n\n'
    _fresh(src, NEW_NAMES_SKY)
    _balanced(_code(body))
    assert _volume_header(body) == _volume_header(original), 'volume signature changed'
    assert 'LOOP_IS_BOUNDED' in original and 'LOOP_IS_BOUNDED' not in _code(body) and 'volatile' not in _code(body)
    assert '.sample(' not in body and '.read(' not in body and 'intersect(' not in body
    assert body.count('skyBase(') == original.count('skyBase(') == 1
    assert body.index('skyBase(') < body.index('for (int i_7'), 'skyBase must stay before the march'
    calls_volume = _code(src).count(' volume(')
    _sky_tap_order(src, body)
    out = _splice(src, a, b, body)
    assert _protected(out) == before, 'protected region changed'
    assert _code(out).count('density_color(') == 0, 'density_color still referenced'
    assert _code(out).count(' volume(') == calls_volume, 'volume callers changed'
    assert len(_calls(out, ('volume',))) == len(_calls(src, ('volume',)))
    assert len(_calls(out, ('cloud_density',))) == len(_calls(src, ('cloud_density',))) - 1   # 仅 volume 一处改走 sky020_density
    return out


# ---------------------------------------------------------------- self-test

def _mutants(src: str) -> None:
    a, b = _water_span(src)
    mut = src[:a] + src[a:b].replace('2350.0', '2351.0', 1) + src[b:]
    try:
        water(mut)
        raise SystemExit('MUTANT ACCEPTED water')
    except AssertionError as e:
        print('  mutant rejected  water 2350→2351:', str(e)[:60])
    a, b = _sky_span(src)
    mut = src[:a] + src[a:b].replace('0.00425', '0.0043', 1) + src[b:]
    try:
        sky(mut)
        raise SystemExit('MUTANT ACCEPTED sky')
    except AssertionError as e:
        print('  mutant rejected  sky 0.00425→0.0043:', str(e)[:60])
    # 在保护区（D 两常量）注入改动：段哈希不变，但须被拒或原样保留。
    for fn in (water, sky):
        alt = src.replace('bool period_has(\n    uint bit,\n    constant Globals& g\n) {\n    return false;',
                          'bool period_has(\n    uint bit,\n    constant Globals& g\n) {\n    return true;', 1)
        if alt != src:
            out = fn(alt)
            assert 'return true;' in out[out.index('bool period_has('):out.index('bool sunset(')]
            print('  protected', fn.__name__, ': period_has body carried through untouched')


def _declared_before_use(out: str, body: str) -> None:
    """替换段里调用的每个非内建函数在 out 中恰有一个定义，且定义位于段内首次出现之前（MSL 先声明后使用）。"""
    at = out.index(body)
    code = _code(body)
    for name in sorted(set(re.findall(r'(?<![\w.:])([A-Za-z_]\w*)\(', code)) - {'if', 'for', 'static_cast', 'return'}):
        heads = [m.start() for m in re.finditer(r'^[\w:<>]+ %s\(\n' % re.escape(name), out, re.M)]
        if not heads and re.search(r'^struct %s \{' % re.escape(name), out, re.M):
            continue   # 结构体构造，如 sea_fsOutput { ... } 之外的 T(...) 形式
        assert len(heads) == 1, ('definition count', name, len(heads))
        first = at + next(m.start() for m in re.finditer(r'(?<![\w.:])%s\(' % re.escape(name), body)
                          if '//' not in body[body.rfind('\n', 0, m.start()) + 1:m.start()])
        assert heads[0] <= first, ('used before definition', name)


def _check_file(path: Path) -> None:
    src = path.read_text()
    tag = path.name
    print(f'{tag}: {_sha(src)}', '(frozen D)' if _sha(src) == D_SHA else '')
    w, s = water(src), sky(src)
    ws, sw = sky(w), water(s)
    assert ws == sw, 'water/sky do not commute'
    assert water(src) == w and sky(src) == s, 'not deterministic'
    for name, out in (('water', w), ('sky', s), ('both', ws)):
        assert _entry_signatures(out) == _entry_signatures(src)
        assert _bindings(out) == _bindings(src)
        assert out.count('tracer.intersect(') == src.count('tracer.intersect(')
        if name != 'sky':
            _declared_before_use(out, (HERE / 'water.metal').read_text())
        if name != 'water':
            _declared_before_use(out, (HERE / 'sky.metal').read_text().rstrip('\n') + '\n\n')
        _balanced(out)
        print(f'  {name:5s} {len(src)} -> {len(out)}  {_sha(out)}')


def _pin(src: str) -> None:
    a, b = _water_span(src)
    c, d = _sky_span(src)
    print('water span sha256', _sha(src[a:b]), f'({b - a} bytes)')
    print('sky   span sha256', _sha(src[c:d]), f'({d - c} bytes)')


def main(argv: list[str]) -> None:
    if argv[:1] == ['--pin']:
        _pin(Path(argv[1] if len(argv) > 1 else VARIANTS / 'D.metal').read_text())
        return
    if argv[:1] == ['--test']:
        paths = [Path(p) for p in argv[1:]] or [VARIANTS / 'D.metal', VARIANTS / 'A.metal']
        d = paths[0].read_text()
        if paths[0].name == 'D.metal':
            assert _sha(d) == D_SHA, 'frozen D.metal changed'
        for p in paths:
            if p.exists():
                _check_file(p)
        print('mutation / protection checks on', paths[0].name)
        _mutants(d)
        print('ok')
        return
    mode, base, out = argv
    src = Path(base).read_text()
    res = {'water': water, 'sky': sky, 'both': lambda t: sky(water(t))}[mode](src)
    Path(out).write_text(res)
    print(f'{mode} base {_sha(src)}\n{mode} out  {_sha(res)}')


if __name__ == '__main__':
    main(sys.argv[1:])
