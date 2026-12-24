#!/bin/bash
# Each process is isolated; one exclusive owner through the entire control + test + control.
set -euo pipefail
cd "$K"
export CAL=1 EXE=sight2
for i in 0 1 2;do
 for p in 1 0;do
  for q in 1 2;do
   l=ABBA; m=BAAB
   if [[ $i = 1 ]];then l=BAAB;m=ABBA;fi
   t=snap${p}q${q}r$i
   python3 -B serial.py env EXCLUSIVE217=1 python3 -B block.py "${t}same:A:A:$p:$q:time:$l" "${t}cross:A:B:$p:$q:time:$m" > "$D/logs/$t" 2>&1
  done
 done
done
