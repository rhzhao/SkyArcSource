#!/bin/bash
set -eu
cd "$K"
export CAL=1 EXE=repro
for p in 1 0;do for i in 0 1 2;do
 t=ref${p}q1r$i
 l=ABBA; m=BAAB
 if [[ $i = 1 ]];then l=BAAB;m=ABBA;fi
 python3 -B block.py "${t}same:A:A:$p:1:time:$l" "${t}cross:A:B:$p:1:time:$m"
done;done
