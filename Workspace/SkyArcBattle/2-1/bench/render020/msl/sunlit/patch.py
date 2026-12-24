"""render020 · 手写 MSL 甲第二轮 · 日间两大热点的独立候选，仅供 Mac 离屏对照。

shadow(src) -> src   建筑太阳遮挡：整段替换 town_sun（手写源 shadow.metal）。
glass(src)  -> src   玻璃光追反射：整段替换 city_reflection，并在其前插入 skyarc_glass_trace（手写源 glass.metal）。

输入、输出都是整份 MSL 文本。基准为冻结正式候选
/Volumes/SkyArcStorage/Diagnostics/0.10.20/metal/ship/variants/D.metal（sha256 794bfae9…dd00c）。
两个函数互相独立，可任意先后叠加，shadow(glass(x)) == glass(shadow(x))。

断言：
* 被替换段逐字哈希核对，基准漂移即失败；替换段外的字节不变。
* 函数签名逐字不变；全部 [[texture/buffer/sampler]] 绑定、fragment/vertex 入口、function_constant 计数不变。
* D 的两个专用化常量 at_night、period_has 本体逐字不变（patch 不触及槽位、时段与入口）。
* 硬件求交入口 tracer.intersect( 计数不变：两个候选都只调用基准已有的 nativeAny / nativeHit / reliefHit。
* 调用点计数按预期变化（见 SHADOW_DELTA、GLASS_DELTA），其余计数不变。
本脚本不编译、不运行 GPU、不写基准文件。
"""
from hashlib import sha256
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
BASE = Path('/Volumes/SkyArcStorage/Diagnostics/0.10.20/metal/ship/variants/D.metal')
BASE_SHA = '794bfae9f34021a560076b05aa64f388bd1721aa3be2ca1af53b02beb46dd00c'

TOWN_SUN_SHA = 'bbc7643247296826fba6966fd01c036997767cf3e10a33be22de7b506f53f780'
CITY_REFLECTION_SHA = '1b50f2a3c2220a06d1c54f5f762833c976a5ef3d214d840a4e2d5e7b26f12924'
FROZEN = {  # D 的两个专用化常量，任何候选都不得改动。
    ('bool', 'at_night'): '8d9096eb7e674fe7a78a3bca2529e5c4845c42ecc79a35dd61c01237bd0a7b66',
    ('bool', 'period_has'): '79b40faa6d569a20291ce8cb9036d778ae4b75926352d0992dd32a993863fcf9',
}
BINDINGS = ('[[texture(', '[[buffer(', '[[sampler(', 'fragment ', 'vertex ', 'kernel ',
            '[[function_constant', '[[stage_in]]', 'tracer.intersect(')
CALLS = ('scene_ray(', 'city_query(', 'city_ray(', 'nativeAny(', 'nativeHit(', 'reliefHit(',
         'terrainReturn(', 'building_light(', 'flying(', 'surface_hit(', 'material(',
         'town_sun(', 'city_reflection(', 'facade_glass(', 'water_radiance(',
         'skyarc_sun_clear(', 'skyarc_glass_trace(')
# town_sun 不再经 city_query，改为直接调 nativeAny、nativeHit 各一次；新增辅助函数 1 处定义 + 5 处调用。
SHADOW_DELTA = {'city_query(': -1, 'nativeAny(': +1, 'nativeHit(': +1, 'skyarc_sun_clear(': +6}
# city_reflection 改调 skyarc_glass_trace（1 处定义 + 1 处调用）；该函数内各调用一次 flying、nativeHit、
# material、surface_hit、building_light、terrainReturn，reliefHit 两处（近段/远段与向上光线共用一处）。
GLASS_DELTA = {'scene_ray(': -1, 'skyarc_glass_trace(': +2, 'flying(': +1, 'nativeHit(': +1,
               'material(': +1, 'surface_hit(': +1, 'building_light(': +1, 'terrainReturn(': +1,
               'reliefHit(': +3}


def _digest(text: str) -> str:
    return sha256(text.encode()).hexdigest()


def _span(src: str, ret: str, name: str) -> tuple[int, int]:
    """顶层函数 [起点, 终点)，含签名与结尾 '}\\n'。"""
    hits = [m.start() for m in re.finditer(r'^' + re.escape(ret) + ' ' + name + r'\(\n', src, re.M)]
    assert len(hits) == 1, (name, len(hits))
    return hits[0], src.index('\n}\n', hits[0]) + 3


def _header(fn: str) -> str:
    return fn[:fn.index('\n) {\n') + 5]


def _counts(src: str) -> dict:
    return {t: src.count(t) for t in BINDINGS + CALLS}


def _replace(src: str, ret: str, name: str, digest: str, body: str, delta: dict, marker: str) -> str:
    assert marker not in src, (marker, 'already applied')
    for (r, n), d in FROZEN.items():
        a, b = _span(src, r, n)
        assert _digest(src[a:b]) == d, (n, 'specialisation constant drifted')
    a, b = _span(src, ret, name)
    original = src[a:b]
    assert _digest(original) == digest, (name, 'baseline drift')
    # 替换段只能是 body 里的新函数；目标函数签名逐字不变。
    ta, tb = _span(body, ret, name)
    assert body.endswith(body[ta:tb]) and _header(body[ta:tb]) == _header(original), (name, 'signature/binding changed')
    head = body[:ta]
    code = head[head.index('\n\n') + 2:] if head.startswith('//') else head  # 去掉文件头注释，保留辅助函数
    replacement = code + body[ta:tb]
    out = src[:a] + replacement + src[b:]
    assert out[:a] == src[:a] and out[a + len(replacement):] == src[b:]
    before, after = _counts(src), _counts(out)
    for token in BINDINGS + CALLS:
        want = before[token] + delta.get(token, 0)
        assert after[token] == want, (name, token, before[token], after[token], want)
    for (r, n), d in FROZEN.items():
        x, y = _span(out, r, n)
        assert _digest(out[x:y]) == d, n
    return out


def shadow(src: str) -> str:
    body = (HERE / 'shadow.metal').read_text(encoding='utf-8')
    assert '0.84 * 1150.0' in body and '0.58' in body and '0.12' in body and 'nativeAny(' in body
    return _replace(src, 'float', 'town_sun', TOWN_SUN_SHA, body, SHADOW_DELTA, 'skyarc_sun_clear(')


def glass(src: str) -> str:
    body = (HERE / 'glass.metal').read_text(encoding='utf-8')
    assert all(k in body for k in ('3200.0', '2350.0', '500.0, 1100.0', '0.78', '12600.0', '3.912'))
    out = _replace(src, 'metal::float3', 'city_reflection', CITY_REFLECTION_SHA, body, GLASS_DELTA, 'skyarc_glass_trace(')
    # 水面路径仍走原 scene_ray，其本体逐字不变。
    a, b = _span(src, 'Bounce', 'scene_ray')
    x, y = _span(out, 'Bounce', 'scene_ray')
    assert src[a:b] == out[x:y]
    return out


if __name__ == '__main__':
    import sys
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE
    base = path.read_text()
    print('base ', len(base), _digest(base), 'frozen D' if _digest(base) == BASE_SHA else 'NOT frozen D')
    s, g = shadow(base), glass(base)
    both = glass(s)
    assert shadow(g) == both
    for label, fn in (('shadow', shadow), ('glass', glass)):
        try:
            fn(fn(base))
            raise SystemExit(label + ': double application not rejected')
        except AssertionError:
            pass
    print('shadow', len(s), _digest(s))
    print('glass ', len(g), _digest(g))
    print('both  ', len(both), _digest(both))
