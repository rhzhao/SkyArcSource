import pathlib
p = pathlib.Path('report.md'); s = p.read_text()
res = """- **负控** 238 项全部符合预期，`run_checks.sh` 其余项也符合预期。
- **220、221 回读复算**（`evidence/regrade-100011/`，10:02 完成，子任务正常 46 / 实际执行 46）：

| 构建 | 运行 | 同版资料 | 诊断观测 | 不可达 | 其中因缺能见度而选库缺证的晴黄昏均衡档运行 |
|---|---|---|---|---|---|
| 220 | 38 | 11 | 4 | 23 | 18 |
| 221 | 148 | 34 | 4 | 110 | 38 |

- 与 R8 相比，220 的同版资料从 22 降到 11、诊断观测从 8 降到 4、不可达从 8 升到 23；221 分别是 58 到 34、8 到 4、82 到 110。变化全部来自晴黄昏均衡档：记录里没有能见度，选库规则只能记缺证。18 加 38 共 56 条，与裁定里说的 56 条一致，本稿没有追认其中任何一条。这 56 条里有 43 条（220 的 15、221 的 28）其余 12 个字段都是已证，只差能见度。
- 这不说明这些运行跑错了库。它说明现有记录不足以确认两臂、两次实采处于同一能见度。
- 类别只有同版资料、诊断观测、不可达。明细在 `evidence/regrade-100011/grades-220-221.md`。"""
assert s.count('__RESULTS__') == 1
s = s.replace('__RESULTS__', res)
for old, new in [
 ("| 8 项：反控（缺能见度时观测 3、观测 2 都缺证）；", "| 7 项：反控（缺能见度时观测 3、观测 2 都缺证）；"),
 ("# MSL / M1 R9 报告 · 2026-12-20 10:08 PST", "# MSL / M1 R9 报告 · 2026-12-20 10:07 PST"),
 ("最小补丁 [r8-to-r9.patch](r8-to-r9.patch)，还原日志 [patch-proof.log](evidence/patch-proof.log)。",
  "最小补丁 [r8-to-r9.patch](r8-to-r9.patch)（`grade.py`、`libtable.py`、`libtable2.py` 不在其中），还原日志 [patch-proof.log](evidence/patch-proof.log)。补丁不带文件权限，两个 .sh 还原后要 `chmod +x`。"),
]:
    assert s.count(old) == 1, old[:30]; s = s.replace(old, new)
p.write_text(s); print('ok')
