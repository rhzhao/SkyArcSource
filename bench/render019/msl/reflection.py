"""render019 · 手写 MSL 乙：玻璃反射与海面光追反射的整份 MSL 替换。

冻结 188，生成基准 /Volumes/SkyArcStorage/Diagnostics/0.10.15/solar/A.metal
（sha256 b6f14ba3…0baecc）。glass() 与 water() 各自独立：输入完整 MSL，输出替换后的整份 MSL，
两者任意先后叠加结果相同。手写源码 glass.metal、water.metal 与本脚本同目录，按 __file__ 定位。

断言保证：只替换预期段落（原段哈希逐字核对），段外字节不变；函数签名与绑定不变；
scene_ray 调用点、硬件求交 tracer.intersect 次数、city_reflection / facade_glass /
water_radiance 调用点均不变。后者针对 reports/isolation172 中 M 移除水面 scene_ray 调用点
后玻璃代码生成出现微差的教训。本脚本不编译、不改绑定、不改基准文件。
"""
from hashlib import sha256
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
GLASS_FUNCS = {
    'city_reflection': 'b23f76c0194a35947d4a7c84e134a3def70339fd9ce356a531bc757f9c742484',
    'facade_glass': 'eba36e03f50a5510b9b5a150819ac40509429dfcee97fe2614e225c33e312c6f',
}
WATER_BEGIN = '    float _e1023 = g.optics.x;\n    if ((_e1023 > 0.5) && (dist_16 < 3900.0)) {\n'
WATER_END = '    metal::float3 _e1105 = c_2;\n'
WATER_SHA = 'a88e251e49c098f63f15097060d8d6305a02df34ae25c6fa0fa927dff611ceff'
# 跨模块不变量：调用点与求交次数。按基准计数，替换前后都须一致。
INVARIANTS = {
    'scene_ray(': 4,           # 1 处定义 + water_radiance、city_reflection、sea_fs 三处调用
    'tracer.intersect(': 5,    # 全部硬件求交入口
    'city_reflection(': 3,
    'facade_glass(': 5,
    'water_radiance(': 3,
    'fragment sea_fsOutput sea_fs(': 1,
}


def _digest(text: str) -> str:
    return sha256(text.encode()).hexdigest()


def _function(src: str, name: str) -> tuple[int, int]:
    """返回顶层函数 name 的 [起点, 终点)，含签名与结尾 '}\\n'。"""
    hits = [m.start() for m in re.finditer(r'^metal::float3 ' + name + r'\(\n', src, re.M)]
    assert len(hits) == 1, (name, len(hits))
    start = hits[0]
    end = src.index('\n}\n', start) + 3
    return start, end


def _header(fn: str) -> str:
    return fn[:fn.index('\n) {\n') + 5]


def _check(src: str) -> None:
    for token, count in INVARIANTS.items():
        assert src.count(token) == count, (token, src.count(token), count)


def _outside_same(old: str, new: str, old_span: tuple[int, int], new_span: tuple[int, int]) -> None:
    assert old[:old_span[0]] == new[:new_span[0]]
    assert old[old_span[1]:] == new[new_span[1]:]


def glass(src: str) -> str:
    """玻璃反射：整段替换 city_reflection 与 facade_glass。"""
    _check(src)
    text = (HERE / 'glass.metal').read_text()
    out = src
    for name, digest in GLASS_FUNCS.items():
        a, b = _function(out, name)
        original = out[a:b]
        assert _digest(original) == digest, (name, 'baseline drift')
        ha, hb = _function(text, name)
        replacement = text[ha:hb]
        assert _header(replacement) == _header(original), (name, 'signature/binding changed')
        assert replacement != original
        assert replacement.count('scene_ray(') == original.count('scene_ray('), name
        assert replacement.count('city_reflection(') == original.count('city_reflection('), name
        new = out[:a] + replacement + out[b:]
        _outside_same(out, new, (a, b), (a, a + len(replacement)))
        out = new
    _check(out)
    return out


def water(src: str) -> str:
    """海面光追反射：替换 sea_fs 中 3900 m 内的 scene_ray 段，water_radiance 与 scene_ray 不动。"""
    _check(src)
    assert src.count(WATER_BEGIN) == 1, src.count(WATER_BEGIN)
    sea = src.index('fragment sea_fsOutput sea_fs(')
    a = src.index(WATER_BEGIN)
    assert a > sea, 'block outside sea_fs'
    b = src.index(WATER_END, a)
    original = src[a:b]
    assert _digest(original) == WATER_SHA, 'baseline drift'
    replacement = (HERE / 'water.metal').read_text()
    assert replacement.endswith('    }\n')
    assert replacement.count('scene_ray(') == original.count('scene_ray(') == 1
    assert '3900.0' in replacement and '2350.0' in replacement
    out = src[:a] + replacement + src[b:]
    _outside_same(src, out, (a, b), (a, a + len(replacement)))
    _check(out)
    return out


if __name__ == '__main__':
    import sys
    base = Path(sys.argv[1] if len(sys.argv) > 1 else '/Volumes/SkyArcStorage/Diagnostics/0.10.15/solar/A.metal').read_text()
    g, w = glass(base), water(base)
    assert glass(w) == water(g)
    print('glass', len(base), '->', len(g), _digest(g))
    print('water', len(base), '->', len(w), _digest(w))
    print('both ', _digest(glass(w)))
