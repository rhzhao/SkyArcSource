import pathlib
p = pathlib.Path('regrade.sh'); s = p.read_text()
def rep(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70]); s = s.replace(old, new)
rep('复算证据等级（R9）', '复算证据等级（R10）')
rep('mkdir -p "$O" "$W"; : > "$O/status.txt"\n',
    'mkdir -p "$O" "$W"; : > "$O/status.txt"\n'
    '# 应有步骤清单先固定下来，与下面实际执行无关。少一步、多一步、重复一步都算故障\n'
    '{ echo planes220; echo planes221\n'
    '  for b in 220 221; do for pl in A-E G-E A-C G-C; do echo "回读-plane$b-$pl"; echo "收据-plane$b-$pl"; done\n'
    '    for a in G GS F FS F2; do echo "回读-adm$b-$a"; echo "收据-adm$b-$a"; done; echo "回读-diag$b-GP"; echo "收据-diag$b-GP"; echo "intake-$b"; echo "verify-$b"; done; } | sort > "$O/expected.txt"\n')
rep('case " ${ok} " in *" ${rc} "*) echo "正常 ${sname} rc=${rc}" >> "$O/status.txt";;',
    'case " ${ok} " in *" ${rc} "*) if [ "${rc}" = "10" ]; then echo "拒收 ${sname} rc=${rc}" >> "$O/status.txt"; else echo "正常 ${sname} rc=${rc}" >> "$O/status.txt"; fi;;')
a = s.index('miss=""; for f in $want;')
s = s[:a] + '''miss=""; for f in $want; do [ -s "$O/$f" ] || miss="$miss $f"; done
awk '{print $2}' "$O/status.txt" | sort > "$O/ran.txt"
drift=$(diff "$O/expected.txt" "$O/ran.txt" | grep -c '^[<>]')        # 应有步骤与实际状态行逐项对，重复也会被查出
bad=$(grep -c '^异常' "$O/status.txt"); rej=$(grep -c '^拒收' "$O/status.txt")
for b in 220 221; do     # 收件退出码与输出里的拒收数必须一致：假 0、假 10 都算故障
  n=$(grep -o '拒收 [0-9]*' "$O/verify-$b.log" 2>/dev/null | awk '{print $2}'); r=$(grep -c "^拒收 intake-$b " "$O/status.txt")
  if [ -z "$n" ] || { [ "$n" != "0" ] && [ "$r" = "0" ]; } || { [ "$n" = "0" ] && [ "$r" != "0" ]; }; then bad=$((bad+1)); echo "异常 intake-$b 的退出码与输出里的拒收数（${n:-读不到}）不一致" >> "$O/status.txt"; fi
done
total=$(grep -c . "$O/expected.txt")
if [ "$bad" != "0" ] || [ -n "$miss" ] || [ "$drift" != "0" ]; then
  echo "故障：异常 $bad 项，步骤清单差 $drift 行，缺文件：${miss:-无}。两个指针都不更新，现场在 $O"; grep '^异常' "$O/status.txt"; exit 2; fi
echo "$O" > tmp/last-complete        # 完整性指针：这一批跑完了、账对得上
if [ "$rej" != "0" ]; then echo "完整但有拒收：应有步骤 $total，其中拒收 $rej。只更新完整性指针，不更新可采用指针"; exit 10; fi
echo "$O" > tmp/last-regrade         # 可采用指针：完整且没有拒收
echo "复算完整且无拒收：应有步骤 $total，正常 $(grep -c '^正常' "$O/status.txt")"; date '+复算时刻 %H:%M:%S'
'''
rep('# 任一子任务异常或少一份预期文件，本脚本非零退出，不更新 tmp/last-regrade，现场保留。',
    '# 退出码：0 完整且无拒收；10 完整但有拒收（只更新 tmp/last-complete，不更新 tmp/last-regrade）；2 故障或缺件（两个指针都不更新）。')
p.write_text(s)
def edit(path, pairs):
    p = pathlib.Path(path); s = p.read_text()
    for old, new in pairs:
        assert s.count(old) == 1, (path, s.count(old), old[:80]); s = s.replace(old, new)
    p.write_text(s)
edit('run_checks.sh', [('# 重跑 M1 R9 的负控', '# 重跑 M1 R10 的负控')])
edit('negctl.py', [
 ('"""negctl · M1 R9 负控自测。', '"""negctl · M1 R10 负控自测。'),
 ("        expect('M4-R8-02', '夜库为 A1 原文且没有任何收据：库来源缺证', j['fields']['库来源']['state'] == '缺证', j['fields']['库来源']['text'][:50])",
  "        expect('M4-R9-01', '主路由库编号写成 5：库来源违例（主路由只会写 0 到 4）', j['fields']['库来源']['state'] == '违例', j['fields']['库来源']['text'][:50])"),
 ("            expect('M4-R8-02', '%s 不能让夜库回退记已证' % tag, j['fields']['库来源']['state'] == '缺证', j['fields']['库来源']['state'])",
  "            expect('M4-R9-01', '主库 5 时，%s 也不能让库来源记已证' % tag, j['fields']['库来源']['state'] == '违例', j['fields']['库来源']['state'])"),
])
s = pathlib.Path('negctl.py').read_text()
old = "print('负控与正控共 %d 项"
assert s.count(old) == 1
pathlib.Path('negctl.py').write_text(s.replace(old, pathlib.Path('tmp/r10block.txt').read_text() + old))
print('ok')
