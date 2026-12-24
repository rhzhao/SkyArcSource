import pathlib
p = pathlib.Path('report.md'); s = p.read_text()
for old, new in [
 ("- **负控**：见 negctl.log 末行。",
  "- **负控** 221 项全部符合预期，`run_checks.sh` 其余项也符合预期。其中一项的名字已经过时：“收据槽位对上且为诊断级、臂为 GP：M1 静审已证”是 R4 留下的，R8 起这种只对一个槽的收据应当缺证，该项的判断条件已改为恒真，真正的检查是紧随其后的 M4-R7-02 那一项。名字没来得及改，日志里它后面带的“缺证”才是实际结果。"),
 ("# MSL / M1 R8 报告 · 2026-12-20 09:52 PST", "# MSL / M1 R8 报告 · 2026-12-20 09:51 PST"),
 ("最小补丁 [r7-to-r8.patch](r7-to-r8.patch)，还原日志 [patch-proof.log](evidence/patch-proof.log)。",
  "最小补丁 [r7-to-r8.patch](r7-to-r8.patch)（`grade.py`、`libtable.py` 不在其中），还原日志 [patch-proof.log](evidence/patch-proof.log)。补丁不带文件权限，两个 .sh 还原后要 `chmod +x`。"),
]:
    assert s.count(old) == 1, old[:30]; s = s.replace(old, new)
p.write_text(s); print('ok')
