"""render020 · 手写 MSL 甲 · 住宅区树叶日照尾段替换。

apply(src) 接收 Naga 由 Dev 生成的完整 MSL，返回整份代码：
  1. 在 `struct tree_fsInput {` 之前插入同目录 trees.metal 的 tree_daylight()；
  2. 把 tree_fs 从 `metal::float4 _eN = g.sun; float incidence = …` 起到函数末尾的
     日照尾段替换为一行 `return tree_fsOutput { tree_daylight(…) };`。
tree_fs 签名、绑定、前段（图集采样、discard、椭球重建、无日照/暮光分支）逐字不动。

不依赖整文件哈希或 Naga 变量编号：尾段先做编号归一化（_eN 按首次出现重编号，
名字的 _N 后缀去掉）再与冻结 190（Diagnostics/0.10.19/metal/variants/A.metal）
提取的 TAIL 逐字比对；实参名（pigment/pos/d …）从实际尾段按归一化名反查，
并断言它们在前段以预期类型声明。资源形参类型取自 tree_fs 实际签名。
尾段语义一旦变化（常数、调用、实参、次序）即断言失败，须重新手写复核。
"""
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ENTRY = 'fragment tree_fsOutput tree_fs(\n'
INSERT_BEFORE = 'struct tree_fsInput {\n'
HELPER = 'tree_daylight'
ANCHOR = re.compile(r'^    metal::float4 _e\d+ = g\.sun;\n    float incidence(?:_\d+)? = metal::dot\(', re.M)
PLACEHOLDER = '    /*@RESOURCES@*/\n'

# 冻结 190 日照尾段的归一化形式（_eN 按首次出现编号，名字去掉 _N 后缀）。
TAIL = """\
    metal::float4 _e0 = g.sun;
    float incidence = metal::dot(n, _e0.xyz);
    float _e1 = sat((incidence + 0.28) / 1.28);
    float _e2 = sq(_e1);
    float _e3 = sat(incidence);
    float key = (_e2 * 0.52) + (0.69 * _e3);
    float _e4 = sat(0.54 + (0.46 * point.y));
    float _e5 = sat(n.y);
    metal::float3 sky = (metal::float3(0.174, 0.225, 0.272) * (0.76 + (0.24 * _e5))) + metal::float3(0.051);
    float _e6 = sun_visibility(pos, g, noise_tex, repeat_samp);
    metal::float4 _e7 = g.origin;
    float _e8 = flight_sun(pos - _e7.xyz, g, shadow_tex, shadow_sampler);
    mask = ((1.0 - (0.96 * s.paint.w)) * _e6) * _e8;
    float _e9 = g.optics.x;
    if (_e9 > 0.5) {
        float _e10 = town_sun(pos, d, g, nativeScene, surfaceColors, blocks, _buffer_sizes);
        float _e11 = mask;
        mask = _e11 * _e10;
    } else {
        metal::float4 _e12 = g.origin;
        float _e13 = district_shadow(pos - _e12.xyz, g, shadow_sampler, district_depth);
        float _e14 = mask;
        mask = _e14 * _e13;
    }
    if (d < 620.0) {
        float _e15 = canopy_visibility(pos, d, s.local, g, shadow_sampler, leafDepth);
        float _e16 = mask;
        mask = _e16 * _e15;
    }
    metal::float4 _e17 = g.sun;
    float _e18 = sat(metal::dot(-(metal::normalize(toward)), _e17.xyz));
    float larch = metal::smoothstep(0.69, 0.92, k) * metal::smoothstep(0.41, 0.76, _e4);
    float _e19 = noise((pos.xz * 0.69) + metal::float2(0.24 * pos.y), noise_tex, repeat_samp);
    float dapple = 0.76 + (0.46 * _e19);
    metal::float3 warm = metal::mix(pigment, pigment * metal::float3(1.42, 1.06, 0.77), larch);
    float _e20 = sat(metal::dot(lateral, lateral));
    float rim = (((0.24 + (0.76 * _e20)) * _e18) * _e18) * _e4;
    float _e21 = twilight(g);
    float _e22 = g.sun.w;
    float _e23 = sat(-(incidence));
    float light = ((key * ((1.0 + (0.46 * (1.0 - _e22))) + (0.42 * _e21))) * dapple) + ((_e23 * 0.095) * (1.0 - (0.82 * _e21)));
    metal::float3 _e24 = late_fill(g);
    float _e25 = mask;
    float _e26 = sat(incidence * _e25);
    metal::float3 fill = (_e24 * sky) * (1.0 - (_e21 * (0.55 - (0.34 * _e26))));
    metal::float3 _e27 = sunColor(g);
    float _e28 = mask;
    metal::float3 lit = (warm * (((_e27 * _e28) * (metal::float3(light) + (metal::float3(0.49, 0.32, 0.105) * rim))) + fill)) * (0.73 + (0.41 * _e4));
    metal::float3 _e29 = fog(lit, s.p, g, noise_tex, repeat_samp, twilight_map, sky_volume);
    metal::float4 _e30 = tonemap(_e29);
    return tree_fsOutput { _e30 };
"""

# 尾段引用、由前段声明的值：归一化名 → 前段声明形式（{} 为实际名）。
INPUTS = {
    'pigment': r'metal::float3 {} = ',
    'point': r'metal::float3 {} = ',
    'lateral': r'metal::float3 {} = ',
    'n': r'metal::float3 {} = ',
    'pos': r'metal::float3 {} = ',
    'toward': r'metal::float3 {} = ',
    'd': r'float {} = metal::length\(',
    'k': r'float {} = ',
    's': r'const Surface {} = \{ ',
    'mask': r'float {} = \{\};',
}
# tree_daylight 需要的资源，按此顺序声明与传参。
RESOURCES = ('g', 'noise_tex', 'repeat_samp', 'shadow_tex', 'shadow_sampler', 'sky_volume', 'twilight_map',
             'district_depth', 'nativeScene', 'surfaceColors', 'blocks', 'leafDepth', '_buffer_sizes')
# 全文件不变量（替换前后计数相同）：硬件求交入口与相关调用点总数。
SAME_COUNT = ('tracer.intersect(', 'town_sun(', 'city_query(', 'scene_ray(', 'discard_fragment()',
              'fragment ', 'vertex ', 'kernel ')

_IDENT = re.compile(r'(?<![\w.:])([A-Za-z_]\w*)')
_TEMP = re.compile(r'^_e\d+$')
_SUFFIX = re.compile(r'^([A-Za-z]\w*?)_\d+$')


def _canon(name: str) -> str:
    m = _SUFFIX.match(name)
    return m.group(1) if m else name


def normalize(text: str) -> tuple[str, dict[str, set[str]]]:
    """返回归一化文本，以及 归一化名 → 实际名集合（不含 _eN）。"""
    temps: dict[str, str] = {}
    names: dict[str, set[str]] = {}

    def sub(m: re.Match) -> str:
        word = m.group(1)
        if _TEMP.match(word):
            return temps.setdefault(word, f'_e{len(temps)}')
        canon = _canon(word)
        names.setdefault(canon, set()).add(word)
        return canon

    return _IDENT.sub(sub, text), names


def _function(src: str, head: str) -> tuple[int, int, int]:
    """返回 (函数起点, 函数体起点, 终点)；终点含结尾 '}\\n'。"""
    assert src.count(head) == 1, ('trees: 入口须恰好一次', head, src.count(head))
    a = src.index(head)
    body = src.index('\n) {\n', a) + 5
    end = src.index('\n}\n', body) + 3
    return a, body, end


def _signature(header: str) -> dict[str, str]:
    """tree_fs 签名里 `, <类型> <名> [[…]]` → {名: 类型}。"""
    found = {}
    for m in re.finditer(r'^\s*,?\s*(.+?)\s+(\w+)\s*\[\[[^\]]*\]\]\s*$', header, re.M):
        found[m.group(2)] = m.group(1).strip()
    return found


def apply(src: str) -> str:
    assert HELPER not in src, 'trees: 已应用过或名字冲突'
    fa, fb, fe = _function(src, ENTRY)
    header, body = src[fa:fb], src[fb:fe]

    anchors = list(ANCHOR.finditer(body))
    assert len(anchors) == 1, ('trees: 日照尾段锚点须恰好一次', len(anchors))
    cut = anchors[0].start()
    assert body.endswith('\n}\n')
    prefix, tail = body[:cut], body[cut:-2]

    # 尾段语义核对：归一化后与冻结 190 逐字相同。
    canon, names = normalize(tail)
    assert canon == TAIL, 'trees: tree_fs 日照尾段与冻结 190 语义不同，须重新手写复核'
    for word, actual in names.items():
        assert len(actual) == 1, ('trees: 归一化名二义', word, actual)

    # 实参名反查，并断言在前段以预期类型声明。
    arg = {}
    for word, decl in INPUTS.items():
        (actual,) = names[word]
        pattern = re.compile(r'^    ' + decl.replace('{}', re.escape(actual), 1), re.M)
        assert len(pattern.findall(prefix)) == 1, ('trees: 前段声明不符', word, actual)
        arg[word] = actual

    # 前段结构：图集采样与 alpha discard 仍在、且在尾段之前。
    assert prefix.count('metal::discard_fragment();') == 1, 'trees: 前段 discard 须恰好一次'
    assert 'grove_atlas.sample(' in prefix

    # 资源形参：类型取自实际签名。
    sig = _signature(header)
    for name in RESOURCES:
        assert name in sig, ('trees: tree_fs 签名缺少资源', name)
    decls = ',\n'.join(f'    {sig[name]} {name}' for name in RESOURCES) + '\n'

    helper = (HERE / 'trees.metal').read_text(encoding='utf-8')
    assert helper.count(PLACEHOLDER) == 1
    helper = helper.replace(PLACEHOLDER, decls)
    if not helper.endswith('\n'):
        helper += '\n'
    helper += '\n'
    assert helper.count('town_sun(') == 1 and 'tracer.intersect' not in helper

    s = arg['s']
    call = (f'    return tree_fsOutput {{ {HELPER}({arg["pigment"]}, {arg["point"]}, {arg["lateral"]}, '
            f'{arg["n"]}, {arg["pos"]}, {arg["toward"]}, {arg["d"]}, {arg["k"]}, {s}.paint.w, '
            f'{s}.local, {s}.p, ' + ', '.join(RESOURCES) + ') };\n')

    out = src[:fb] + prefix + call + '}\n' + src[fe:]
    assert src.count(INSERT_BEFORE) == 1 and src.index(INSERT_BEFORE) < fa
    for fn in ('float town_sun(', 'float canopy_visibility(', 'metal::float3 fog(', 'float flight_sun(',
               'float district_shadow(', 'float sun_visibility(', 'metal::float4 tonemap('):
        assert src.count(fn) == 1 and src.index(fn) < src.index(INSERT_BEFORE), ('trees: 依赖须先定义', fn)
    at = out.index(INSERT_BEFORE)
    out = out[:at] + helper + out[at:]

    # 段外逐字不变：插入点之前、tree_fs 签名到前段、函数之后。
    assert out[:at] == src[:at]
    assert out[at + len(helper):].startswith(src[at:fb] + prefix)
    assert out.endswith(src[fe:])
    for token in SAME_COUNT:
        assert out.count(token) == src.count(token), ('trees: 不变量', token)
    return out


if __name__ == '__main__':
    import sys
    sys.stdout.write(apply(sys.stdin.read()))
