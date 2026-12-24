import pathlib
def edit(path, pairs):
    p = pathlib.Path(path); s = p.read_text()
    for old, new in pairs:
        assert s.count(old) == 1, (path, s.count(old), old[:80]); s = s.replace(old, new)
    p.write_text(s)
edit('intake.py', [
 ("各库来源与 route 一致；night=%s:%s' % loaded.get('night', ('?', '?')))",
  "各库来源与 route 一致；night=%s:%s%s' % (loaded.get('night', ('?', '?')) + ('；启动行里没有出现的槽：%s' % gone if gone else '',)))"),
])
edit('regrade.sh', [
 ('复算证据等级（R8）', '复算证据等级（R9）'),
 ('检查类只接受 0，收件类接受 0 或 1（有拒收）。', '检查类只接受 0；收件类接受 0 或 10（10 专指有拒收），程序出错是 2，不算正常；收件输出另由 verify_intake.py 核完整和运行数。'),
 ('  step intake-$b "0 1" python3 -B intake.py', '  step intake-$b "0 10" python3 -B intake.py'),
 ('  want="$want intake-$b/intake.json"\n', '  step verify-$b "0" python3 -B verify_intake.py $O/intake-$b/intake.json $D/frames/b$b/images/*/ > $O/verify-$b.log 2>&1\n  want="$want intake-$b/intake.json"\n'),
 ('echo "$O" > tmp/last-regrade; echo "复算完整：$(wc -l < "$O/status.txt") 个子任务全部正常"',
  'echo "$O" > tmp/last-regrade; echo "复算完整：子任务正常 $(grep -c \'^正常\' "$O/status.txt") / 实际执行 $(grep -c . "$O/status.txt")"'),
])
edit('run_checks.sh', [('# 重跑 M1 R8 的负控', '# 重跑 M1 R9 的负控')])
edit('negctl.py', [
 ('"""negctl · M1 R8 负控自测。', '"""negctl · M1 R9 负控自测。'),
 ("               [f[k]['state'] for k in ('选库规则', '库来源', '飞行状态', '库源文')] == ['已证', '已证', '已证', '缺证'], str({k: v['state'] for k, v in f.items()}))",
  "               [f[k]['state'] for k in ('选库规则', '库来源', '飞行状态', '库源文')] == ['缺证', '已证', '已证', '缺证'], str({k: v['state'] for k, v in f.items()}))"),
 ("expect('JM-R7-01', '晴黄昏缺 visibility：预期不可判；观测到 3 则一致，观测到 2 则缺证',\n"
  "       libtable2.expected(1, 1, 0, None, None)[0] == set() and libtable2.judge(3, 1, 1, 0, None, None)[0] == '一致'\n"
  "       and libtable2.judge(2, 1, 1, 0, None, None)[0] == '缺证')",
  "import libtable3\n"
  "expect('M4-R8-01', '反控：晴黄昏缺 visibility 时，观测到 3 和观测到 2 都是缺证，不凭库号补能见度',\n"
  "       libtable3.expected(1, 1, 0, None, None)[0] == set() and libtable3.judge(3, 1, 1, 0, None, None)[0] == '缺证'\n"
  "       and libtable3.judge(2, 1, 1, 0, None, None)[0] == '缺证')\n"
  "expect('M4-R8-01', '有 visibility 才可判：0 且观测 3 一致；1 且观测 2 一致；1 却观测 3 自报矛盾',\n"
  "       [libtable3.judge(3, 1, 1, 0, None, 0)[0], libtable3.judge(2, 1, 1, 0, None, 1)[0], libtable3.judge(3, 1, 1, 0, None, 1)[0]] == ['一致', '一致', '自报矛盾'])\n"
  "expect('M4-R8-01', '缺 visibility 而观测到 0 或 1：两种可能的预期都是特化库，仍判真实回退', libtable3.judge(1, 1, 1, 0, None, None)[0] == '真实回退')\n"
  "fx = libtable3.facts(3, 1, 1, 0, None, None)\n"
  "expect('JM-R8-01', '三件事分开报：有观测、不可独立预测、相符为空', fx['有观测'] is True and fx['可独立预测'] is False and fx['相符'] is None)"),
])
s = pathlib.Path('negctl.py').read_text()
old = "print('负控与正控共 %d 项"
assert s.count(old) == 1
pathlib.Path('negctl.py').write_text(s.replace(old, pathlib.Path('tmp/r9block.txt').read_text() + old))
print('ok')
