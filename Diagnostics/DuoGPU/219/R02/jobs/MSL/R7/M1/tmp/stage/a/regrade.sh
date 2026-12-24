#!/bin/bash
# 回读冻结的 220、221 实采并复算证据等级（R6）。输入只读。每次运行写进一个新的 evidence/regrade-<时刻>/，不覆盖旧结果。
# 这里的冻结是“回读自冻”：冻结值取自包内已装好的目录本身，只能得到受限准入，不是 apply219 --package 的独立进包冻结。
cd "$(dirname "$0")"; M="$PWD"; export TMPDIR="$M/tmp" PYTHONDONTWRITEBYTECODE=1
D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02; A=$D/baseline/A1
O="evidence/regrade-$(date +%H%M%S)"; W="tmp/regrade-$(date +%H%M%S)"
test ! -e "$O" || { echo "$O 已存在，拒绝覆盖"; exit 1; }
mkdir -p "$O" "$W"
python3 -B planes.py $D/reviews/R2/MSL/input/M5/gi_deltas.json $A $W/planes220 > $O/planes220.log 2>&1
python3 -B planes.py $D/jobs/02/R3/G3/gc3_deltas.json $A $W/planes221 > $O/planes221.log 2>&1
for b in 220 221; do for pl in A-E G-E A-C G-C; do
  ( python3 -B msl219.py check $A $W/planes$b/$pl on --json $O/read-plane$b-$pl.json > /dev/null 2>&1
    python3 -B msl219.py check $A $W/planes$b/$pl on --frozen $O/read-plane$b-$pl.json --json $O/plane$b-$pl.json > $O/plane$b-$pl.log 2>&1 ) &
done; done; wait
for spec in 220:dev220a 221:dev221c; do b=${spec%%:*}; pk=${spec#*:}; dir=$D/packages/$pk/proof/src/graphics/src/apple/bench219
  for a in G GS F FS F2; do case $a in GS|FS) md=split;; *) md=on;; esac
    ( python3 -B msl219.py check $A $dir/$a $md --json $O/read$b-$a.json > /dev/null 2>&1
      python3 -B msl219.py check $A $dir/$a $md --package --frozen $O/read$b-$a.json --json $O/adm$b-$a.json > $O/adm$b-$a.log 2>&1; echo "回读进包口径 $b $a exit=$? $(grep '^合计' $O/adm$b-$a.log)" ) &
  done
  ( python3 -B msl219.py check $A $dir/GP on --allow-ray-kernel reflectedHit --json $O/read$b-GP.json > /dev/null 2>&1
    python3 -B msl219.py check $A $dir/GP on --allow-ray-kernel reflectedHit --frozen $O/read$b-GP.json --json $O/diag$b-GP.json > $O/diag$b-GP.log 2>&1 ) &
done; wait
for spec in 220:dev220a 221:dev221c; do b=${spec%%:*}; pk=${spec#*:}
  M1S=""; for f in $O/plane$b-*.json $O/adm$b-*.json $O/diag$b-GP.json; do M1S="$M1S --m1 $f"; done
  IM=""; for d in $D/frames/b$b/images/*/; do IM="$IM --images $d"; done
  EX=""; for p in $D/images/b$b/gi-pair/*/report.json; do [ -f "$p" ] && EX="$EX --pair $p"; done
  [ -d $D/images/b$b/m5east ] && EX="$EX --archive $D/images/b$b/m5east"
  python3 -B intake.py --out $O/intake-$b --baseline-src $D/baseline/src218 --a1 $A $IM --proof $b=$D/packages/$pk/proof/src --libs $b=$W/planes$b $M1S $EX; echo "intake $b exit=$?"
done
echo "$O" > tmp/last-regrade; date '+复算时刻 %H:%M:%S'
