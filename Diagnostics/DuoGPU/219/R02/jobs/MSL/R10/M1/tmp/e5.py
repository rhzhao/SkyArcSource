import pathlib
p = pathlib.Path('report.md'); s = p.read_text()
for old, new in [
 ("- **负控** __NEG__ 项全部符合预期，`run_checks.sh` 其余项也符合预期。",
  "- **负控** 255 项全部符合预期，`run_checks.sh` 其余项也符合预期。第一次跑是 254/255：R9 留下的一项写的是“能见度越界当作没有记录，缺证”，而本轮按 M5 的口径把越界值当非法值记违例，旧预期不再成立。我把这一项的预期改成违例后只重跑了负控；第一次的日志留在 `evidence/negctl-first-run-254of255.log`。"),
 ("| 6 项：三处同为 0 已证；枚举 0 米值 8000 违例；flight 与 route 不同违例；逐行漂移违例；只有米值 0 已证；完全缺列缺证 |",
  "| 7 项：三处同为 0 已证；枚举 0 米值 8000 违例；flight 与 route 不同违例；逐行漂移违例；只有米值 0 已证；完全缺列缺证；越界值违例 |"),
 ("# MSL / M1 R10 收尾报告 · 2026-12-20 10:28 PST", "# MSL / M1 R10 收尾报告 · 2026-12-20 10:30 PST"),
 ("最小补丁 [r9-to-r10.patch](r9-to-r10.patch)，还原日志 [patch-proof.log](evidence/patch-proof.log)。",
  "最小补丁 [r9-to-r10.patch](r9-to-r10.patch)（7 个文件，`grade.py` 和三张选库表不在其中），还原日志 [patch-proof.log](evidence/patch-proof.log)。补丁不带文件权限，两个 .sh 还原后要 `chmod +x`。"),
]:
    assert s.count(old) == 1, old[:30]; s = s.replace(old, new)
assert '__' not in s.replace('__pycache__', '')
p.write_text(s); print('ok')
