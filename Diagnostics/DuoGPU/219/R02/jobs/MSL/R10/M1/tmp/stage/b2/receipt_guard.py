#!/usr/bin/env python3
"""receipt_guard · grade.py 之外的补充拒绝项和证据类别（R7）。grade.py 是冻结终稿，一字不改。

    classify(收据, apply_file=None, seal_shas=None, grade=None) -> {'grade', 'class', 'why'}

证据类别四种。R6 的“真正独立签章”一词作废，本工具不再给出任何“独立”结论：
    外部封签已核  左端是 check 的准入级收据，右端是整份成功的 apply219 产出报告，两者逐项对上，并且
                  报告指纹和五库指纹都出现在调用方另外给的封签清单里。封签清单必须由封包方写、由主线程
                  从候选之外取得；本工具只负责比对，清单本身可信与否不归本工具判断
    同版资料      收据有效，但没有外部封签，或任何一项对不上。它只说明“这份文本现在过静态规则”
    诊断观测      诊断级收据
    不可达        没有收据、收据无效、入口混用

规则（JM-R6-01、M4-R6-01、M4-R6-07）：
    左端只能是 check 收据。apply219 的报告单独拿来永远只是生产记录，最高同版资料
    右端按原字节严读：无重复键、tool 为 apply219 R5、package、written、mode=on、frozen_from.kind=apply、
        frozen_from.sha256 等于它自己的 patch_sha256、自身为准入级
    收据的 frozen_from.sha256 必须等于右端整份文件的 sha256。不再接受“补丁指纹相同”这个替代条件
    两端的五库指纹、mode、night_policy、blind 必须相同；收据必须是准入级，受限准入不行
    时间不参与升级。at 只在给了封包时间时用来发现逆序，逆序则降级
"""
import hashlib
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gradelock  # noqa: E402

CLASSES = ('同版资料', '诊断观测', '不可达')        # R8：没有可信的包外清单定义之前，不存在更高的类别
_APPLY_ONLY = ('patch', 'patch_sha256', 'written', 'out_sha256')


def _no_dup(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError('重复键')
    return dict(pairs)


def entry_mixing(r):
    """返回入口混用的理由列表，空表示没有混用。"""
    why = []
    tool = str(r.get('tool', ''))
    has = [k for k in _APPLY_ONLY if k in r]
    if tool.startswith('apply219'):
        miss = [k for k in _APPLY_ONLY if k not in r]
        if miss:
            why.append('apply219 报告缺产出字段 %s' % miss)
        elif r.get('out_sha256') != r.get('cand_sha256'):
            why.append('apply219 报告的 out_sha256 与 cand_sha256 不同')
        if 'cand_dir' in r:
            why.append('apply219 报告不应带 cand_dir')
    elif tool.startswith('msl219'):
        if has:
            why.append('check 收据不应带产出字段 %s' % has)
        if not r.get('cand_dir'):
            why.append('check 收据缺 cand_dir')
    return why


def classify(r, apply_file=None, seal_shas=None, grade=None, package_at=None):
    grade = grade or gradelock.load()
    g, why = grade.receipt_grade(r)
    out = {'grade': g, 'class': '不可达', 'digest_match': False, 'why': list(why)}
    if g == '无效':
        return out
    mix = entry_mixing(r)
    if mix:
        out['why'] = ['入口混用：' + '；'.join(mix)]
        return out
    if g == '诊断':
        out['class'] = '诊断观测'
        return out
    out['class'] = '同版资料'

    def stay(msg):
        out['why'].append(msg)
        return out
    if str(r.get('tool', '')).startswith('apply219'):
        return stay('apply219 的报告只是生产记录，不能当收据的左端')
    if g != '准入':
        return stay('收据是受限准入')
    if apply_file is None:
        return stay('没有给出 apply219 的产出报告')
    raw = Path(apply_file).read_bytes()
    try:
        fz = json.loads(raw.decode('utf-8'), object_pairs_hook=_no_dup)
    except (ValueError, UnicodeDecodeError) as e:
        return stay('产出报告不是可严读的 JSON（%s）' % e)
    sha = hashlib.sha256(raw).hexdigest()
    checks = (
        (isinstance(fz, dict) and fz.get('tool') == 'apply219 R5' and not entry_mixing(fz), '右端不是 apply219 的产出报告'),
        (isinstance(fz, dict) and fz.get('package') is True and fz.get('written') is True, '右端不是已写出的进包产出'),
        (isinstance(fz, dict) and fz.get('mode') == 'on' == r.get('mode'), '两端不都是 on 模式'),
        (isinstance(fz, dict) and fz.get('night_policy') == r.get('night_policy'), '两端 night_policy 不同'),
        (isinstance(fz, dict) and fz.get('cand_sha256') == r.get('cand_sha256'), '两端五库指纹不同'),
        (isinstance(fz, dict) and fz.get('blind') == r.get('blind'), '两端盲区清单不同（工具版本不同）'),
        (isinstance(fz, dict) and isinstance(fz.get('frozen_from'), dict) and fz['frozen_from'].get('kind') == 'apply'
         and fz['frozen_from'].get('sha256') == fz.get('patch_sha256'), '右端没有引用它自己的补丁指纹'),
        (r['frozen_from'].get('sha256') == sha, '收据引用的不是这一整份产出报告的字节'),
    )
    for ok, msg in checks:
        if not ok:
            return stay(msg)
    if grade.receipt_grade(fz)[0] != '准入':
        return stay('右端自身不是准入级')
    if not seal_shas:
        return stay('没有外部封签清单。本工具不凭时间或自述升级')
    need = [sha] + [r['cand_sha256'][l] for l in grade.LIBS]
    miss = [x[:12] for x in need if x not in set(seal_shas)]
    if miss:
        return stay('封签清单里没有这些指纹：%s' % miss)
    if package_at is not None and str(fz.get('at', '')) >= str(package_at):
        return stay('时间逆序：产出报告自述出具于 %s，不早于封包 %s' % (fz.get('at'), package_at))
    # R8：包外可信清单的身份、构建、臂、任务、槽位归属、消费记录都还没有定义，调用方给的词集合可以是自产的，
    # 所以这里不升级。只单列“摘要相符”这个事实，类别封顶同版资料。
    out['digest_match'] = True
    out['why'].append('摘要相符：收据、整份产出报告、五库指纹与所给清单对得上。清单来源本工具无法确认，不据此升级')
    return out


if __name__ == '__main__':
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(2)
    r = json.loads(Path(args[0]).read_text(encoding='utf-8'), object_pairs_hook=_no_dup)      # 左端同样严读，重复键即报错
    seal = set(Path(args[2]).read_text(encoding='utf-8').split()) if len(args) > 2 else None
    res = classify(r, args[1] if len(args) > 1 else None, seal)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    sys.exit(1 if res['class'] == '不可达' else 3)       # 没有任何情况返回 0：3 表示有效但未封签，1 表示不可达
