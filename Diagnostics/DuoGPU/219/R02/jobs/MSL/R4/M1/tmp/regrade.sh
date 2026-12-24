#!/bin/bash
# 回读冻结的 220、221 实采并复算证据等级。只读输入，只写本目录 evidence/ 和 tmp/。
cd "$(dirname "$0")/.."; M="$PWD"; export TMPDIR="$M/tmp" PYTHONDONTWRITEBYTECODE=1
D=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02; A=$D/baseline/A1
rm -rf tmp/planes220 tmp/planes221
python3 -B planes.py $D/reviews/R2/MSL/input/M5/gi_deltas.json $A tmp/planes220 > evidence/planes220.log 2>&1
python3 -B planes.py $D/jobs/02/R3/G3/gc3_deltas.json $A tmp/planes221 > evidence/planes221.log 2>&1
for b in 220 221; do for pl in A-E G-E A-C G-C; do
  python3 -B msl219.py check $A tmp/planes$b/$pl on --json evidence/plane$b-$pl.json > evidence/plane$b-$pl.log 2>&1 &
done; done; wait
for spec in 220:dev220a 221:dev221c; do b=${spec%%:*}; pk=${spec#*:}; dir=$D/packages/$pk/proof/src/graphics/src/apple/bench219
  for a in G GS F FS F2; do case $a in GS|FS) md=split;; *) md=on;; esac
    ( python3 -B msl219.py check $A $dir/$a $md --package --frozen evidence/pkg$b-$a.json --json evidence/adm$b-$a.json > evidence/adm$b-$a.log 2>&1; echo "adm $b $a exit=$? $(grep '^合计' evidence/adm$b-$a.log)" ) &
  done; done; wait
for spec in 220:dev220a 221:dev221c; do b=${spec%%:*}; pk=${spec#*:}
  M1S=""; for f in evidence/plane$b-*.json evidence/adm$b-*.json evidence/pkg$b-GP.json; do M1S="$M1S --m1 $f"; done
  IM=""; for d in $D/frames/b$b/images/*/; do IM="$IM --images $d"; done
  python3 -B intake.py --out evidence/intake-$b --baseline-src $D/baseline/src218 --a1 $A $IM --proof $b=$D/packages/$pk/proof/src --libs $b=tmp/planes$b $M1S $(for p in $D/images/b$b/gi-pair/*/report.json; do [ -f "$p" ] && echo "--pair $p"; done); echo "intake $b exit=$?"
done
date '+复算时刻 %H:%M:%S'
