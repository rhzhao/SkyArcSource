#!/bin/bash
# 回读冻结的 220、221 实采并复算证据等级（R10）。输入只读。每次运行写进新的 evidence/regrade-<时刻>/，不覆盖旧结果。
# 冻结是“回读自冻”，只能得到受限准入。每个子任务的退出码逐个收集：检查类只接受 0；收件类接受 0 或 10（10 专指有拒收），程序出错是 2，不算正常；收件输出另由 verify_intake.py 核完整和运行数。
# 退出码：0 完整且无拒收；10 完整但有拒收（只更新 tmp/last-complete，不更新 tmp/last-regrade）；2 故障或缺件（两个指针都不更新）。
cd "$(dirname "$0")"; M="$PWD"; export TMPDIR="$M/tmp" PYTHONDONTWRITEBYTECODE=1
D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02; A=$D/baseline/A1
O="evidence/regrade-$(date +%H%M%S)"; W="tmp/regrade-$(date +%H%M%S)"
test ! -e "$O" || { echo "$O 已存在，拒绝覆盖"; exit 1; }
mkdir -p "$O" "$W"; : > "$O/status.txt"
# 应有步骤清单先固定下来，与下面实际执行无关。少一步、多一步、重复一步都算故障
{ echo planes220; echo planes221
  for b in 220 221; do for pl in A-E G-E A-C G-C; do echo "回读-plane$b-$pl"; echo "收据-plane$b-$pl"; done
    for a in G GS F FS F2; do echo "回读-adm$b-$a"; echo "收据-adm$b-$a"; done; echo "回读-diag$b-GP"; echo "收据-diag$b-GP"; echo "intake-$b"; echo "verify-$b"; done; } | sort > "$O/expected.txt"
step() { local sname="$1" ok="$2" rc; shift 2; "$@"; rc=$?
         case " ${ok} " in *" ${rc} "*) if [ "${rc}" = "10" ]; then echo "拒收 ${sname} rc=${rc}" >> "$O/status.txt"; else echo "正常 ${sname} rc=${rc}" >> "$O/status.txt"; fi;; *) echo "异常 ${sname} rc=${rc} 预期 ${ok}" >> "$O/status.txt";; esac; }
two() { local name="$1" dir="$2" mode="$3" x; shift 3; local ro=(); for x in "$@"; do [ "$x" = "--package" ] || ro+=("$x"); done
        step "回读-${name}" "0" python3 -B msl219.py check $A "$dir" $mode "${ro[@]}" --json "$O/read-${name}.json" > /dev/null 2>&1
        step "收据-${name}" "0" python3 -B msl219.py check $A "$dir" $mode "$@" --frozen "$O/read-${name}.json" --json "$O/${name}.json" > "$O/${name}.log" 2>&1; }
step planes220 "0" python3 -B planes.py $D/reviews/R2/MSL/input/M5/gi_deltas.json $A $W/planes220 > $O/planes220.log 2>&1
step planes221 "0" python3 -B planes.py $D/jobs/02/R3/G3/gc3_deltas.json $A $W/planes221 > $O/planes221.log 2>&1
want=""
for b in 220 221; do for pl in A-E G-E A-C G-C; do two plane$b-$pl $W/planes$b/$pl on & want="$want plane$b-$pl.json"; done; done; wait
for spec in 220:dev220a 221:dev221c; do b=${spec%%:*}; pk=${spec#*:}; dir=$D/packages/$pk/proof/src/graphics/src/apple/bench219
  for a in G GS F FS F2; do case $a in GS|FS) md=split;; *) md=on;; esac; two adm$b-$a $dir/$a $md --package & want="$want adm$b-$a.json"; done
  two diag$b-GP $dir/GP on --allow-ray-kernel reflectedHit & want="$want diag$b-GP.json"
done; wait
for spec in 220:dev220a 221:dev221c; do b=${spec%%:*}; pk=${spec#*:}
  M1S=""; for f in $O/plane$b-*.json $O/adm$b-*.json $O/diag$b-GP.json; do M1S="$M1S --m1 $f"; done
  IM=""; for d in $D/frames/b$b/images/*/; do IM="$IM --images $d"; done
  EX=""; for p in $D/images/b$b/gi-pair/*/report.json; do [ -f "$p" ] && EX="$EX --pair $p"; done
  [ -d $D/images/b$b/m5east ] && EX="$EX --archive $D/images/b$b/m5east"
  step intake-$b "0 10" python3 -B intake.py --out $O/intake-$b --baseline-src $D/baseline/src218 --a1 $A $IM --proof $b=$D/packages/$pk/proof/src --libs $b=$W/planes$b $M1S $EX
  step verify-$b "0" python3 -B verify_intake.py $O/intake-$b/intake.json $D/frames/b$b/images/*/ > $O/verify-$b.log 2>&1
  want="$want intake-$b/intake.json"
done
miss=""; for f in $want; do [ -s "$O/$f" ] || miss="$miss $f"; done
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
if [ "$rej" != "0" ]; then echo "完整但有拒收：应有步骤 ${total}，其中拒收 ${rej}。只更新完整性指针，不更新可采用指针"; exit 10; fi
echo "$O" > tmp/last-regrade         # 可采用指针：完整且没有拒收
echo "复算完整且无拒收：应有步骤 ${total}，正常 $(grep -c '^正常' "$O/status.txt")"; date '+复算时刻 %H:%M:%S'
