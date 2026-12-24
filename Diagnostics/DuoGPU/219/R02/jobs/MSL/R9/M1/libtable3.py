#!/usr/bin/env python3
"""libtable3 · 飞行选库公共表第三版（取代 libtable2.py，旧表保留不动）。纯标准库，无依赖，可整份复制。

依据冻结母本 src218/graphics/src/apple/scene.rs：use_daylight 28-38、use_clear_dusk 40-42、use_night_town 87-103；
选择完成后按实际选中的管线对象写 library 的位置在 1109-1113（rt 1、daylight 2、clear_dusk 3、其余 0），iOS 夜间 nocturnal 写 4。
编号 5（night）只用于 night_town 单个 PSO，不会写进 route 的 library 列。

expected(period, quality, weather, nocturnal_loaded, visibility) -> (允许的 library 编号集合, 说明)
    period 0-3，quality 任意整数（不是 1 一律 hardware），weather 只认 0、1、2，visibility 为整数或 None。
    晴黄昏走 clear_dusk 的条件是 weather == 0 且 visibility == 0；visibility 为 None 时返回空集合。
    任何入参类型或取值不在范围内都返回空集合，不抛异常，不推定。

judge(observed, period, quality, weather, nocturnal_loaded, visibility) -> (结论, 说明)
    以 route 里记录的 library（母本代码按实际选中对象写入，候选改不到）为观测值，自报值只作一致性核对：
    '一致'      观测值与自报值推出的预期相符。缺能见度的晴黄昏没有预期，观测到 2 或 3 都是缺证：
                观测到 3 只说明当时选了 clear_dusk，不能反过来当作能见度的记录
    '自报矛盾'  观测值在 {2,3,4} 里而与自报预期不同
    '真实回退'  预期 {2,3,4} 而观测到 0 或 1：特化库没有被选中。这一趟不得计入候选或 A 对照
    '缺证'      凭现有输入无法判定
"""
import json
import sys


def expected(period, quality, weather, nocturnal_loaded, visibility=None):
    if not all(type(x) is int for x in (period, quality, weather)) or nocturnal_loaded not in (True, False, None):
        return set(), '入参类型不对，无法判定'
    if visibility is not None and type(visibility) is not int:
        return set(), 'visibility 类型不对，无法判定'
    if period not in (0, 1, 2, 3):
        return set(), '未知时段'
    if weather not in (0, 1, 2):
        return set(), '未定义的天气 %d，不推定' % weather
    if quality != 1:
        return {1}, '非均衡档走 hardware'
    if period == 0:
        return {2}, '均衡白天走 daylight'
    if period == 1:
        if weather != 0:
            return {2}, '均衡非晴黄昏走 daylight'
        if visibility is None:
            return set(), '晴黄昏还要看 visibility，记录里没有'
        return ({3}, '均衡晴且无雾的黄昏走 clear_dusk') if visibility == 0 else ({2}, '均衡晴而有雾的黄昏走 daylight')
    if period == 2:
        return {1}, '暮光走 hardware'
    if nocturnal_loaded is True:
        return {4}, '均衡夜间且 nocturnal 已加载'
    if nocturnal_loaded is False:
        return {1}, '均衡夜间但 nocturnal 未加载，主库记 1（城镇 PSO 另用 night，须另核其加载）'
    return set(), '夜间需要 nocturnal 的加载状态才能判定'


def judge(observed, period, quality, weather, nocturnal_loaded, visibility=None):
    if type(observed) is not int:
        return '缺证', '没有观测到的 library'
    want, why = expected(period, quality, weather, nocturnal_loaded, visibility)
    if not want:
        if period == 1 and quality == 1 and weather == 0 and visibility is None and type(period) is int and observed in (0, 1):
            # 两种可能的预期（2 或 3）都是特化库，所以观测到 0、1 仍可判回退；观测到 2 或 3 则一律不可判
            return '真实回退', '自报晴黄昏均衡档却观测到 %d，特化库没有被选中' % observed
        return '缺证', why
    if observed in want:
        return '一致', '%s，观测 %d' % (why, observed)
    if observed in (0, 1) and want <= {2, 3, 4}:
        return '真实回退', '%s，却观测到 %d：特化库没有被选中' % (why, observed)
    return '自报矛盾', '%s，却观测到 %d' % (why, observed)


def rows():
    out = []
    for p in (0, 1, 2, 3):
        for q in (0, 1, 2, 3):
            for w in (0, 1, 2, 3):
                for n in (True, False, None):
                    for v in (None, 0, 1):
                        libs, why = expected(p, q, w, n, v)
                        out.append({'period': p, 'quality': q, 'weather': w, 'nocturnal_loaded': n, 'visibility': v, 'libraries': sorted(libs), 'why': why})
    return out


if __name__ == '__main__':
    json.dump(rows(), sys.stdout, ensure_ascii=False, indent=1)
    print()


def facts(observed, period, quality, weather, nocturnal_loaded, visibility=None):
    """把三件事分开报：有没有观测、能不能由自报值独立预测、两者是否相符。推导出来的东西永远不记成观测。"""
    want, why = expected(period, quality, weather, nocturnal_loaded, visibility)
    seen = type(observed) is int
    return {'有观测': seen, '可独立预测': bool(want), '相符': (observed in want) if (seen and want) else None, '预期': sorted(want), '说明': why}
