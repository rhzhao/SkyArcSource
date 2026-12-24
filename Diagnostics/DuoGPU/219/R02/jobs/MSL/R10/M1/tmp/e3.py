import json, pathlib
from collections import Counter
O = 'evidence/regrade-101842'
c = {}
for b in ('220', '221'):
    rs = json.load(open('%s/intake-%s/intake.json' % (O, b)))['runs']
    c[b] = (len(rs), Counter(r['class'] for r in rs), sum(1 for r in rs if r['grade'] == '静态与记录齐备（未验画质/命中/同代）'),
            sum(1 for r in rs if r['fields']['选库规则']['state'] == '缺证' and '能见度 未记录' in r['fields']['选库规则']['text'] and r['period'] == 1 and r['quality'] == 1))
print(c)
res = """- **负控** __NEG__ 项全部符合预期，`run_checks.sh` 其余项也符合预期。
- **220、221 回读复算**（`%s/`，10:20 完成）：应有步骤 46，实际状态 46 行全部正常，没有拒收，退出码 0，完整性指针和可采用指针都指向它。`verify_intake.py` 对两份输出的重算都一致。

| 构建 | 运行 | 同版资料 | 诊断观测 | 不可达 | 其中晴黄昏均衡档缺能见度 |
|---|---|---|---|---|---|
| 220 | %d | %d | %d | %d | %d |
| 221 | %d | %d | %d | %d | %d |

- 计数与 R9 相同。本轮新增的规则（主库只认 0 到 4、正式臂不得带平面、运行头摘要、票据模式、能见度多源、后置封顶）没有改变任何一个真实运行的类别：现有数据里没有主库 5、没有带平面的正式臂、没有能见度列，正式臂原本就都是受限。这不说明这些规则对，只说明真实数据没有踩到它们。
- 不带“受限”的最高等级在两个构建里都是 %d 个。
- 明细在 `%s/grades-220-221.md`，逐字段逐帧在同目录的 `intake-220/`、`intake-221/`。""" % (
    O, c['220'][0], c['220'][1]['同版资料'], c['220'][1]['诊断观测'], c['220'][1]['不可达'], c['220'][3],
    c['221'][0], c['221'][1]['同版资料'], c['221'][1]['诊断观测'], c['221'][1]['不可达'], c['221'][3], c['220'][2] + c['221'][2], O)
p = pathlib.Path('report.md'); s = p.read_text()
assert s.count('__RESULTS__') == 1
p.write_text(s.replace('__RESULTS__', res)); print('ok')
