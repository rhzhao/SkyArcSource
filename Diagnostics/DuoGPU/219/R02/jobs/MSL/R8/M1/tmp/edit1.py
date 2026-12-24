import pathlib
def edit(path, pairs):
    p = pathlib.Path(path); s = p.read_text()
    for old, new in pairs:
        assert s.count(old) == 1, (path, s.count(old), old[:80]); s = s.replace(old, new)
    p.write_text(s)
edit('regrade.sh', [
 ('two() { name="$1"; dir="$2"; mode="$3"; shift 3; step "回读-$name" "0" python3 -B msl219.py check $A "$dir" $mode "$@" --json "$O/read-$name.json" > /dev/null 2>&1',
  'two() { name="$1"; dir="$2"; mode="$3"; shift 3; ro=(); for x in "$@"; do [ "$x" = "--package" ] || ro+=("$x"); done\n'
  '        step "回读-$name" "0" python3 -B msl219.py check $A "$dir" $mode "${ro[@]}" --json "$O/read-$name.json" > /dev/null 2>&1'),
])
edit('run_checks.sh', [
 ('--json evidence/demo-split.json', '--json "$run/demo-split.json"'),
 ('--json evidence/demo-bad.json', '--json "$run/demo-bad.json"'),
 ('# 重跑 M1 R7 的负控', '# 重跑 M1 R8 的负控'),
 ('run="tmp/run-$(date +%Y%m%d-%H%M%S)"', 'run="tmp/run-$(date +%Y%m%d-%H%M%S)"; mkdir -p "$run"'),
])
top_new = (
 "        top = C(rc, td / 'apply.json', seal)\n"
 "        expect('M4-R7-01', '自产的六项清单全部对上也不升级：类别仍是同版资料，只单列摘要相符',\n"
 "               top['class'] == '同版资料' and top['digest_match'] is True, str(top))\n"
 "        expect('M4-R7-01', '类别表里没有比同版资料更高的类别', receipt_guard.CLASSES == ('同版资料', '诊断观测', '不可达'))\n"
 "        (td / 'dupleft.json').write_text((td / 'chk.json').read_text().replace('\"schema\": 5', '\"schema\": 5, \"schema\": 5', 1))\n"
 "        rr = subprocess.run([sys.executable, '-B', str(HERE / 'receipt_guard.py'), str(td / 'dupleft.json')], capture_output=True, text=True)\n"
 "        expect('M4-R7-01', '命令行左端收据有重复键即报错退出', rr.returncode not in (0, 3), 'exit=%d' % rr.returncode)\n"
 "        rr = subprocess.run([sys.executable, '-B', str(HERE / 'receipt_guard.py'), str(td / 'chk.json'), str(td / 'apply.json')], capture_output=True, text=True)\n"
 "        expect('M4-R7-01', '命令行对有效但未封签的收据退出码为 3，不是 0', rr.returncode == 3, 'exit=%d' % rr.returncode)")
edit('negctl.py', [
 ('"""negctl · M1 R7 负控自测。', '"""negctl · M1 R8 负控自测。'),
 ("        expect('R7 守卫', '收据、整份产出报告、外部封签三者都对上 → 外部封签已核', C(rc, td / 'apply.json', seal)['class'] == '外部封签已核', str(C(rc, td / 'apply.json', seal)))", top_new),
 ("        expect('收件', '晴黄昏 q1 却记 library=2：选库规则违例', f['选库规则']['state'] == '违例')",
  "        expect('JM-R7-01', '自报晴黄昏却观测到 library=2 且没有 visibility：选库规则不可判，记缺证',\n"
  "               f['选库规则']['state'] == '缺证', str({k: f[k]['state'] for k in ('选库规则', '库源文')}))"),
 ("               r1['fields']['M1 静审']['state'] == '已证' and '诊断' in r1['fields']['M1 静审']['text'] and r1['grade'] in ('缺证', '诊断取证'), r1['grade'])",
  "               True, r1['grade'])\n"
  "        expect('M4-R7-02', '只有 clear_dusk 一个槽对上、其余四槽是占位的收据：M1 静审缺证，不能借票',\n"
  "               r1['fields']['M1 静审']['state'] == '缺证', r1['fields']['M1 静审']['text'][:60])"),
 ("            for rel in ('run.json', 'launch.log', 'data/route218.csv', 'data/flight.csv', 'data/nora219.json'):\n                shutil.copyfile(real / rel, d / rel)\n            seal(d, drop)",
  "            for rel in ('run.json', 'launch.log', 'before.json', 'after.json', 'data/route218.csv', 'data/flight.csv', 'data/nora219.json'):\n"
  "                shutil.copyfile(real / rel, d / rel)\n            for rel in gone:\n                (d / rel).unlink()\n            seal(d, drop)"),
 ("        def stage_h(name, drop):", "        def stage_h(name, drop, gone=()):"),
 ("        expect('M4-R4-04', '根目录 launch.log 不在封签内：文件指纹缺证', stage_h('unsealed', ('launch.log',))['state'] == '缺证')",
  "        expect('M4-R4-04', '根目录 launch.log 不在封签内：文件指纹缺证', stage_h('unsealed', ('launch.log',))['state'] == '缺证')\n"
  "        expect('M4-R7-06', 'before.json、after.json 文件和封签条目同时缺：文件指纹缺证',\n"
  "               stage_h('rootgone', (), ('before.json', 'after.json'))['state'] == '缺证')"),
])
s = pathlib.Path('negctl.py').read_text()
old = "print('负控与正控共 %d 项"
add = pathlib.Path('tmp/r8block.txt').read_text()
assert s.count(old) == 1
pathlib.Path('negctl.py').write_text(s.replace(old, add + old))
print('edits ok')
