#!/usr/bin/env python3
"""grade · M1 与 M5 共用的收据分级。纯标准库，无其他依赖，可整文件复制。

receipt_grade(收据) -> (等级, 理由列表)。收据是 msl219.py check --json 或 apply219.py --json 的输出。

    准入   进包口径、零放行、零 FAIL、五库齐全、结构完整。只说明静态规则过了，可以作为进正式包的静态前提
    诊断   零 FAIL、结构完整，唯一允许的放行是 --allow-ray-kernel reflectedHit。只能用于独立诊断包取证，
           不得进正式包或计时包
    无效   其余一切：有 FAIL、缺库、结构不完整、带其他任何放行、工具版本不对

等级只描述这份静态收据本身，不包含逐像素、命中、同代、编译等任何实测含义。
"""
LIBS = ('hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
TOOLS = ('msl219 R4', 'apply219 R4')
DIAG_KERNELS = {'reflectedHit'}


def receipt_grade(r):
    why = []
    if not isinstance(r, dict) or r.get('tool') not in TOOLS:
        return '无效', ['不是 R4 工具出的收据（tool=%r）' % (r.get('tool') if isinstance(r, dict) else None)]
    fs = r.get('findings')
    if not isinstance(fs, list) or not fs:
        return '无效', ['没有 findings']
    if any(f.get('level') == 'FAIL' for f in fs):
        why.append('含 FAIL')
    shas = r.get('cand_sha256') or {}
    if set(shas) != set(LIBS) or not all(isinstance(v, str) and len(v) == 64 for v in shas.values()):
        why.append('cand_sha256 不是完整五库')
    shape = {f.get('lib') for f in fs if f.get('cat') == '形状' and f.get('level') == 'INFO'}
    chain = {f.get('lib') for f in fs if f.get('cat') == '链' and f.get('level') == 'INFO'}
    if not set(LIBS) <= shape:
        why.append('缺逐库形状记录 %s' % sorted(set(LIBS) - shape))
    if not {'daylight', 'nocturnal', 'clear_dusk', 'night'} <= chain:
        why.append('缺特化链记录 %s' % sorted({'daylight', 'nocturnal', 'clear_dusk', 'night'} - chain))
    if r.get('mode') not in ('on', 'split'):
        why.append('模式 %r 不可分级' % r.get('mode'))
    other = {k: r.get(k) for k in ('waive', 'allow_missing', 'allow_bind') if r.get(k)}
    if other:
        why.append('带不允许的放行 %s' % other)
    kernels = set(r.get('allow_ray_kernel') or [])
    if not kernels <= DIAG_KERNELS:
        why.append('求交核放行超出 %s' % sorted(DIAG_KERNELS))
    if why:
        return '无效', why
    if r.get('package') is True and not kernels:
        return '准入', ['进包口径，零放行，night 策略 %s' % r.get('night_policy', 'chain')]
    return '诊断', ['放行 %s' % sorted(kernels) if kernels else '非进包口径']
