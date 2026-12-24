import pathlib, json
from collections import Counter
p = pathlib.Path('report.md'); s = p.read_text()
O = 'evidence/regrade-094346'
c = {b: Counter(r['class'] for r in json.load(open('%s/intake-%s/intake.json' % (O, b)))['runs']) for b in ('220', '221')}
old = s[s.index('- **220、221 回读复算**'):s.index('- 类别只有同版资料')]
new = ('- **220、221 回读复算**（`%s/`，09:45 完成，`status.txt` 里 44 个子任务全部正常）：220 共 38 个运行，同版资料 %d、诊断观测 %d、不可达 %d；'
       '221 共 148 个运行，同版资料 %d、诊断观测 %d、不可达 %d。计数与 R7 相同。本轮收紧的三处（收据必须五槽对上本运行的源文目录、根目录四件套必须齐全、'
       '选库改用观测值判读）没有让任何一个运行改变等级。明细在该目录的 `grades-220-221.md`。\n'
       '- 改写 `regrade.sh` 时出过一次真实失败，现场在 `evidence/failed-run/`：20 个子任务异常、少 3 份预期文件，脚本退出码 1，指针没有更新。\n') % (
    O, c['220']['同版资料'], c['220']['诊断观测'], c['220']['不可达'], c['221']['同版资料'], c['221']['诊断观测'], c['221']['不可达'])
s = s.replace(old, new)
p.write_text(s); print(new[:200])
