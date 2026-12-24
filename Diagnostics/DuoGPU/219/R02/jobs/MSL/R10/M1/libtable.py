#!/usr/bin/env python3
"""libtable · 飞行选库规则的公共表（M1 出表，M5 接入）。纯标准库，无依赖，可整份复制。定稿后不改，改就换文件名。

依据冻结母本 src218/graphics/src/apple/scene.rs：
    use_daylight      28-38 行   只在 quality == 1、时段为白天或黄昏时成立
    use_clear_dusk    40-42 行   use_daylight 且黄昏且 climate、atmosphere 为 0（晴）
    use_night_town    87-103 行  夜间、quality == 1
    library 赋值      218 的 1123-1127 行：rt 管线 1，daylight 2，clear_dusk 3，其余 0；iOS 上 nocturnal 管线 4
    编号 5（night）只用于 night_town 单个 PSO（pipeline.rs:225-226），不会写进 route 的 library 列

expected(period, quality, weather, nocturnal_loaded) -> (允许的 library 编号集合, 说明)
    集合为空表示凭这四个输入无法判定，调用方必须记缺证，不得猜。
    period 0 白天、1 黄昏、2 暮光、3 夜；quality 1 为均衡，其余值一律走 hardware；weather 0 为晴；
    nocturnal_loaded 取 True、False 或 None（未知）。入参类型不对同样返回空集合，不抛异常。
"""
import json
import sys


def expected(period, quality, weather, nocturnal_loaded):
    ints = all(type(x) is int for x in (period, quality, weather))
    if not ints or nocturnal_loaded not in (True, False, None):
        return set(), '入参类型不对，无法判定'
    if period not in (0, 1, 2, 3):
        return set(), '未知时段'
    if quality != 1:
        return {1}, '非均衡档走 hardware'
    if period == 0:
        return {2}, '均衡白天走 daylight'
    if period == 1:
        return ({3}, '均衡晴黄昏走 clear_dusk') if weather == 0 else ({2}, '均衡非晴黄昏走 daylight')
    if period == 2:
        return {1}, '暮光走 hardware'
    if nocturnal_loaded is True:
        return {4}, '均衡夜间且 nocturnal 已加载'
    if nocturnal_loaded is False:
        return {1}, '均衡夜间但 nocturnal 未加载，主库记 1（城镇 PSO 另用 night）'
    return set(), '夜间需要 nocturnal 的加载状态才能判定'


def rows():
    out = []
    for p in (0, 1, 2, 3):
        for q in (0, 1, 2, 3):
            for w in (0, 1):
                for n in (True, False, None):
                    libs, why = expected(p, q, w, n)
                    out.append({'period': p, 'quality': q, 'weather': w, 'nocturnal_loaded': n, 'libraries': sorted(libs), 'why': why})
    return out


if __name__ == '__main__':
    json.dump(rows(), sys.stdout, ensure_ascii=False, indent=1)
    print()
