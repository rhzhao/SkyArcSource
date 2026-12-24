#!/usr/bin/env python3
"""reread · M1 端独立复读同一组实物收据，用终稿和旧稿各分一次级，列出差异。只读输入。

    python3 -B reread.py <新输出目录> <旧稿 grade.py 路径> <收据根目录>…

终稿经 gradelock 加载（指纹不符即拒绝）。旧稿只为对照而加载，结果不作任何用途。
每份带 tool 字段的 JSON 记：文件指纹、tool、旧稿等级、终稿等级、证据类别（receipt_guard，没有冻结文件和封包时间可用，
所以这里最多到“同版资料”）。
"""
import hashlib
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gradelock  # noqa: E402
import receipt_guard  # noqa: E402


def main(argv):
    out, old_path, roots = Path(argv[1]), Path(argv[2]), [Path(x) for x in argv[3:]]
    if out.exists():
        print('%s 已存在，拒绝覆盖' % out)
        return 1
    final = gradelock.load()
    spec = importlib.util.spec_from_file_location('grade_old', old_path)
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    old_sha = gradelock.digest(old_path)
    rows = []
    for root in roots:
        for f in sorted(root.rglob('*.json')):
            raw = f.read_bytes()
            try:
                r = json.loads(raw.decode('utf-8'))
            except ValueError:
                continue
            if not isinstance(r, dict) or 'tool' not in r or 'findings' not in r:
                continue

            def run(mod):
                try:
                    g, why = mod.receipt_grade(json.loads(raw.decode('utf-8')))
                    return g, '；'.join(why)[:160]
                except Exception as e:           # 旧稿对畸形输入会抛异常，如实记下
                    return '抛出 %s' % type(e).__name__, str(e)[:120]
            go, wo = run(old)
            gn, wn = run(final)
            cls = receipt_guard.classify(r, grade=final)
            rows.append({'root': str(root), 'file': str(f.relative_to(root)), 'sha256': hashlib.sha256(raw).hexdigest(), 'tool': r.get('tool'),
                         'old': go, 'old_why': wo, 'final': gn, 'final_why': wn, 'class': cls['class']})
    out.mkdir(parents=True)
    md = ['# 实物收据复读 · M1 端（R6）', '', '终稿 grade.py `%s`，旧稿 `%s`（%s）。' % (gradelock.FINAL, old_sha, old_path), '',
          '| 收据根目录 | 份数 | 旧稿等级 → 终稿等级 | 证据类别 |', '|---|---|---|---|']
    for root in roots:
        rs = [x for x in rows if x['root'] == str(root)]
        pair = Counter((x['old'], x['final']) for x in rs)
        cls = Counter(x['class'] for x in rs)
        md.append('| `%s` | %d | %s | %s |' % (root, len(rs), '；'.join('%s → %s ×%d' % (a, b, n) for (a, b), n in sorted(pair.items())) or '—',
                                              '；'.join('%s %d' % kv for kv in sorted(cls.items())) or '—'))
    diff = [x for x in rows if x['old'] != x['final']]
    md += ['', '## 新旧等级不同的收据（%d 份）' % len(diff), '']
    md += ['- `%s/%s`：旧稿 %s，终稿 %s（%s）' % (Path(x['root']).parts[-4] + '/' + Path(x['root']).parts[-2], x['file'], x['old'], x['final'], x['final_why']) for x in diff[:80]] or ['没有。']
    md += ['', '共 %d 份收据。终稿等级：%s。证据类别：%s。' % (len(rows), dict(Counter(x['final'] for x in rows)), dict(Counter(x['class'] for x in rows)))]
    # 边界例：合成收据，只为列出两版 grade.py 的行为差异，不是实物
    Z = {l: '0' * 64 for l in final.LIBS}
    good = {'tool': 'msl219 R5', 'schema': 5, 'mode': 'on', 'package': True, 'night_policy': 'chain', 'cand_sha256': dict(Z), 'frozen': dict(Z),
            'frozen_from': {'kind': 'apply', 'sha256': 'a' * 64, 'tool': 'apply219 R5'}, 'blind': ['x'], 'waive': [], 'allow_missing': [], 'allow_bind': [],
            'allow_ray_kernel': [], 'cand_dir': 'x',
            'findings': [{'level': 'INFO', 'cat': '形状', 'lib': l, 'where': l, 'msg': '{"changed": [], "added": [], "removed": []}'} for l in final.LIBS]
            + [{'level': 'INFO', 'cat': '链', 'lib': l, 'where': l, 'msg': 'ok'} for l in final.CHAINED]}
    shape = lambda msg: [dict(good['findings'][0], msg=msg)] + good['findings'][1:]
    cases = (('合格基准', {}), ('schema 为 5.0', {'schema': 5.0}), ('schema 为 True', {'schema': True}),
             ('形状 msg 为 null', {'findings': shape('null')}), ('形状 msg 为列表', {'findings': shape('[]')}),
             ('形状 msg 有重复键', {'findings': shape('{"changed": [], "changed": [], "added": [], "removed": []}')}),
             ('blind 不是字符串列表', {'blind': 'x'}), ('缺 blind', {'blind': None}),
             ('自称 apply 冻结但冻结文件 tool 不是 apply219 R5', {'frozen_from': {'kind': 'apply', 'sha256': 'a' * 64, 'tool': 'msl219 R5'}}),
             ('多出未知库名的链记录', {'findings': good['findings'] + [{'level': 'INFO', 'cat': '链', 'lib': 'extra', 'where': 'extra', 'msg': 'x'}]}),
             ('非进包 night_policy=a1 但 night 不是 A1', {'package': False, 'night_policy': 'a1'}),
             ('进包 night_policy=a1 但 night 不是 A1', {'night_policy': 'a1'}))
    md += ['', '## 两版 grade.py 的边界差异（合成例）', '', '| 例 | 旧稿 7786c394 | 终稿 1168d5df |', '|---|---|---|']
    bound = []
    for name, kw in cases:
        res = []
        for mod in (old, final):
            try:
                res.append(mod.receipt_grade(json.loads(json.dumps(dict(good, **kw))))[0])
            except Exception as e:
                res.append('抛出 %s' % type(e).__name__)
        bound.append({'case': name, 'old': res[0], 'final': res[1]})
        md.append('| %s | %s | %s |' % (name, res[0], res[1]))
    md.append('')
    md.append('旧稿会把上表中终稿判无效的若干例判成有效，个别还会抛异常。实物收据里没有落在这些边界上的，所以上面实物表的新旧等级全部相同。')
    (out / 'reread.md').write_text('\n'.join(md) + '\n', encoding='utf-8')
    (out / 'reread.json').write_text(json.dumps({'final': gradelock.FINAL, 'old': old_sha, 'boundary': bound, 'rows': rows}, ensure_ascii=False, indent=1), encoding='utf-8')
    print(md[-1])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
