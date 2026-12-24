#!/usr/bin/env python3
"""receipt_guard · grade.py 之外的补充拒绝项和证据类别。grade.py 是冻结终稿，一字不改；新增判断都放在这里。

    classify(收据, frozen_file=None, package_at=None, grade=None) -> {'grade', 'class', 'why'}

证据类别只有四种，对外报告一律用这四个词：
    真正独立签章  准入级收据，且冻结文件经本函数独立复读确认：它是 apply219 --package 的产出报告、
                  已写出、指纹与收据一致，并且出具时间早于该包的封包时间
    同版资料      收据有效，但冻结值是对同一份已装好的材料回读得到的，或自称 apply 却无法独立确认、
                  或冻结文件晚于封包（迟到签名）。它只说明“这份文本现在过静态规则”，不能替历史包补证
    诊断观测      诊断级收据
    不可达        没有收据、收据无效、入口混用，或材料不足以判断

补充拒绝（grade.py 不管、这里管）：
    入口混用      apply219 的产出报告必须带 patch、patch_sha256、written、out_sha256；check 的收据必须带 cand_dir
                  且不得带这些产出字段。两类字段混在一起的收据不可达
    自称独立冻结  frozen_from.kind=apply 时必须给出冻结文件并复读：文件指纹等于 frozen_from.sha256，
                  或（对 apply219 自己的报告）patch_sha256 等于 frozen_from.sha256
    迟到签名      冻结文件的出具时间不早于封包时间，降为同版资料
"""
import hashlib
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gradelock  # noqa: E402

CLASSES = ('真正独立签章', '同版资料', '诊断观测', '不可达')
_APPLY_ONLY = ('patch', 'patch_sha256', 'written', 'out_sha256')


def _when(text):
    """ISO 时间转成可比较的 (日期时间, 时区偏移分钟) 归一 UTC 秒近似；解析不了返回 None。"""
    m = re.match(r'(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(?:\.\d+)?(Z|[-+]\d\d:?\d\d)?$', str(text))
    if not m:
        return None
    import calendar
    y, mo, d, h, mi, s = (int(x) for x in m.groups()[:6])
    off = m.group(7)
    mins = 0 if off in (None, 'Z') else (1 if off[0] == '+' else -1) * (int(off[1:3]) * 60 + int(off[-2:]))
    return calendar.timegm((y, mo, d, h, mi, s)) - mins * 60 if off else None


def entry_mixing(r):
    """返回入口混用的理由列表，空表示没有混用。"""
    why = []
    tool = r.get('tool', '')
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


def classify(r, frozen_file=None, package_at=None, grade=None):
    grade = grade or gradelock.load()
    g, why = grade.receipt_grade(r)
    out = {'grade': g, 'class': '不可达', 'why': list(why)}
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
    ff = r['frozen_from']
    if ff['kind'] != 'apply':
        out['why'].append('回读自冻，只说明这份文本现在过静态规则')
        return out
    if frozen_file is None:
        out['why'].append('自称 apply 冻结但没有给出冻结文件，无法独立确认')
        return out
    raw = Path(frozen_file).read_bytes()
    try:
        fz = json.loads(raw.decode('utf-8'))
    except ValueError:
        out['why'].append('冻结文件不是可读的 JSON')
        return out
    same_file = hashlib.sha256(raw).hexdigest() == ff['sha256'] or (r.get('tool', '').startswith('apply219') and fz.get('patch_sha256') == ff['sha256'])
    okay = (isinstance(fz, dict) and fz.get('tool') == 'apply219 R5' and fz.get('package') is True and fz.get('written') is True
            and fz.get('cand_sha256') == r['cand_sha256'] and not entry_mixing(fz) and grade.receipt_grade(fz)[0] in ('准入', '受限准入'))
    if not same_file or not okay:
        out['why'].append('冻结文件复读未通过：%s' % ('指纹与 frozen_from 不符' if not same_file else '不是有效的 apply219 --package 产出或指纹与收据不同'))
        return out
    if package_at is None:
        out['why'].append('没有给出封包时间，无法确认冻结先于封包')
        return out
    t0, t1 = _when(fz.get('at')), _when(package_at)
    if t0 is None or t1 is None:
        out['why'].append('冻结文件或封包的时间无法解析（%r / %r）' % (fz.get('at'), package_at))
        return out
    if t0 >= t1:
        out['why'].append('迟到签名：冻结文件出具于 %s，不早于封包 %s，不能替历史包补证' % (fz.get('at'), package_at))
        return out
    if g == '准入':
        out['class'] = '真正独立签章'
        out['why'] = ['准入级；冻结文件经复读确认，出具于封包之前']
    else:
        out['why'].append('冻结独立，但收据为受限准入')
    return out


if __name__ == '__main__':
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(2)
    r = json.loads(Path(args[0]).read_text(encoding='utf-8'))
    res = classify(r, args[1] if len(args) > 1 else None, args[2] if len(args) > 2 else None)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    sys.exit(0 if res['class'] != '不可达' else 1)
