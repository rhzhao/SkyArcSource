#!/bin/bash
# 回读冻结的 220、221 实采并复算证据等级（R9）。输入只读。每次运行写进新的 evidence/regrade-<时刻>/，不覆盖旧结果。
# 冻结是“回读自冻”，只能得到受限准入。每个子任务的退出码逐个收集：检查类只接受 0；收件类接受 0 或 10（10 专指有拒收），程序出错是 2，不算正常；收件输出另由 verify_intake.py 核完整和运行数。
# 任一子任务异常或少一份预期文件，本脚本非零退出，不更新 tmp/last-regrade，现场保留。
cd "$(dirname "$0")"; M="$PWD"; export TMPDIR="$M/tmp" PYTHONDONTWRITEBYTECODE=1
D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02; A=$D/baseline/A1
O="evidence/regrade-$(date +%H%M%S)"; W="tmp/regrade-$(date +%H%M%S)"
test ! -e "$O" || { echo "$O 已存在，拒绝覆盖"; exit 1; }
mkdir -p "$O" "$W"; : > "$O/status.txt"
step() { local sname="$1" ok="$2" rc; shift 2; "$@"; rc=$?
         case " ${ok} " in *" ${rc} "*) echo "正常 ${sname} rc=${rc}" >> "$O/status.txt";; *) echo "异常 ${sname} rc=${rc} 预期 ${ok}" >> "$O/status.txt";; esac; }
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
bad=$(grep -c '^异常' "$O/status.txt")
if [ "$bad" != "0" ] || [ -n "$miss" ]; then echo "复算不完整：异常 $bad 项，缺文件：${miss:-无}。未更新指针，现场在 $O"; grep '^异常' "$O/status.txt"; exit 1; fi
echo "$O" > tmp/last-regrade; echo "复算完整：子任务正常 $(grep -c '^正常' "$O/status.txt") / 实际执行 $(grep -c . "$O/status.txt")"; date '+复算时刻 %H:%M:%S'
