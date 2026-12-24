#!/usr/bin/env python3
"""grade · M1 与 M5 共用的唯一收据分级（R5）。纯标准库，无其他依赖，可整份复制，不要另写同名版本。

receipt_grade(收据) -> (等级, 理由列表)。收据是 msl219.py check --json 或 apply219.py --json 的输出。
字段约定见 sync/receipt-fields.md。

    准入      结构合格、0 FAIL、进包口径、零放行、mode=on、night 逐字节入链、冻结值来自 apply219 --package
    受限准入  进包口径且 0 FAIL，但带下列限制之一（理由里逐条列出）：
              night 原文回退而 hardware 不是 A1（混源，禁夜间混态，需 C03 运行时锁）；
              mode=split（只作接口对照）；回读自冻（不是独立进包冻结）
    诊断      结构合格、0 FAIL、非进包口径，放行只有 allow_ray_kernel == ["reflectedHit"] 或为空
    无效      其余一切。R4 及更早的收据也无效

等级只描述这份静态收据，不含逐像素、命中、同代、编译等任何实测含义，也不是发布批准。
"""
import json
import re

LIBS = ('hardware', 'daylight', 'clear_dusk', 'nocturnal', 'night')
CHAINED = ('daylight', 'clear_dusk', 'nocturnal', 'night')
TOOLS = ('msl219 R5', 'apply219 R5')
SCHEMA = 5
DIAG_KERNELS = ['reflectedHit']
A1_HARDWARE = '20a0a8c643175b3644bca7d691c5c75bcd8a0a041e8ea80da849f91fe2e7f6d9'
A1_NIGHT = '231dfbd80d4627b0b204a730088411a581a7ce90c60ddecf2734d841c0dd6ce6'
RANK = {'无效': 0, '诊断': 1, '受限准入': 2, '准入': 3}
_HEX = re.compile(r'[0-9a-f]{64}')


def _no_dup(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError('重复键')
    return dict(pairs)


def _shas(d):
    return isinstance(d, dict) and set(d) == set(LIBS) and all(isinstance(v, str) and _HEX.fullmatch(v) for v in d.values())


def receipt_grade(r):
    if not isinstance(r, dict) or r.get('tool') not in TOOLS or type(r.get('schema')) is not int or r.get('schema') != SCHEMA:
        return '无效', ['不是 R5 工具出的收据（tool=%r schema=%r）' % ((r.get('tool'), r.get('schema')) if isinstance(r, dict) else (None, None))]
    why = []
    if r.get('mode') not in ('on', 'split'):
        why.append('模式 %r 不可分级' % r.get('mode'))
    if type(r.get('package')) is not bool:
        why.append('package 不是布尔值')
    if r.get('night_policy') not in ('chain', 'a1'):
        why.append('night_policy=%r 不在 chain、a1 之内' % r.get('night_policy'))
    if not _shas(r.get('cand_sha256')):
        why.append('cand_sha256 不是完整五库的 64 位小写 hex')
    elif r.get('frozen') != r.get('cand_sha256'):
        why.append('没有冻结值，或冻结值与被检指纹不同')
    ff = r.get('frozen_from')
    if not (isinstance(ff, dict) and ff.get('kind') in ('apply', 'readback') and isinstance(ff.get('sha256'), str) and _HEX.fullmatch(ff['sha256'])):
        why.append('frozen_from 缺失或不合格')
    elif ff['kind'] == 'apply' and ff.get('tool') != 'apply219 R5':
        why.append('frozen_from.kind=apply 但冻结文件不是 apply219 R5 出的')
    if not (type(r.get('blind')) is list and all(type(x) is str for x in r['blind'])):
        why.append('blind 不是字符串列表')
    for k in ('waive', 'allow_missing', 'allow_bind', 'allow_ray_kernel'):
        if type(r.get(k)) is not list:
            why.append('%s 不是列表' % k)
    if any(r.get(k) for k in ('waive', 'allow_missing', 'allow_bind')):
        why.append('带不允许的放行 %s' % {k: r.get(k) for k in ('waive', 'allow_missing', 'allow_bind') if r.get(k)})
    if r.get('allow_ray_kernel') not in ([], DIAG_KERNELS):
        why.append('求交核放行只能是 [] 或 %s' % DIAG_KERNELS)
    fs = r.get('findings')
    ok = type(fs) is list and fs and all(isinstance(f, dict) and all(type(f.get(k)) is str and f[k] for k in ('level', 'cat', 'lib', 'where', 'msg')) for f in fs)
    if not ok:
        why.append('findings 结构不合格')
    else:
        if any(f['level'] not in ('INFO', 'WARN') for f in fs):
            why.append('含 FAIL 或未知级别')
        if any('【已豁免】' in f['msg'] for f in fs):
            why.append('含已豁免项')
        for cat, slots in (('形状', LIBS), ('链', CHAINED)):
            rows = [f for f in fs if f['cat'] == cat and f['lib'] != '*']      # 未知库名的记录不过滤，留下来让计数不符
            if sorted(f['lib'] for f in rows) != sorted(slots) or any(f['level'] != 'INFO' or f['where'] != f['lib'] for f in rows):
                why.append('%s 记录不是每库恰好一条 INFO' % cat)
            elif cat == '形状':
                for f in rows:
                    try:
                        obj = json.loads(f['msg'], object_pairs_hook=_no_dup)
                        good = type(obj) is dict and set(obj) == {'added', 'removed', 'changed'} and all(
                            type(v) is list and all(type(x) is str for x in v) for v in obj.values())
                    except (ValueError, TypeError):
                        good = False
                    if not good:
                        why.append('形状记录 %s 不是合格 JSON' % f['lib'])
    if r.get('night_policy') == 'a1' and _shas(r.get('cand_sha256')) and r['cand_sha256']['night'] != A1_NIGHT:
        why.append('night_policy=a1 但 night 指纹不是 A1 原文')          # 进包与非进包都核
    if why:
        return '无效', why
    if not r['package']:
        return '诊断', ['非进包口径' + ('，放行 reflectedHit' if r['allow_ray_kernel'] else '')]
    if r['allow_ray_kernel']:
        return '无效', ['进包口径不得放行求交核']
    limits = []
    if r['night_policy'] == 'a1':
        if r['cand_sha256']['hardware'] != A1_HARDWARE:
            limits.append('night 逐库原文回退而 hardware 为候选：混源，禁夜间混态，需 C03 运行时锁定后才可用于夜间')
    if r['mode'] == 'split':
        limits.append('split 只作纯接口对照，不是正式方案')
    if ff['kind'] != 'apply':
        limits.append('回读自冻：冻结值取自已装好的目录，不是 apply219 --package 的独立产出')
    return ('受限准入', limits) if limits else ('准入', ['进包口径，零放行，night 入链，独立冻结'])


def lowest(grades):
    """多份收据取最低等级，结果与顺序无关。grades 为 [(等级, 理由), …]。"""
    return min(grades, key=lambda g: (RANK[g[0]], json.dumps(g[1], ensure_ascii=False, sort_keys=True)))
