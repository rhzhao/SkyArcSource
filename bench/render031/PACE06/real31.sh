#!/bin/bash
# GUI only. No external input, simulated user, installation, or display settings.
set -euo pipefail
cd "$K"
function order31 {
 python3 -B serial.py env EXCLUSIVE217=1 caffeinate -di python3 -B show31.py "$@"
}
case "$1" in
  marker)
   for k in 0 40 45 48 48 45 40 0;do
    idx=$(("${idx:-0}"+1))
    order31 "ev${idx}:a:1:1:mark:A:$k:47"
   done
   python3 -B serial.py python3 -B latency31.py;;
  base)
   for order in 11 01 12 02;do
    p=${order:0:1};q=${order:1:1}
    for ab in ABBA BAAB;do
     if [[ $ab == ABBA ]];then grp='eq pair';else grp='pair eq';fi
     for v in $grp;do
      key=B;if [[ $v == eq ]];then key=A;fi
      order31 "live${order}${v}:nora:$p:$q:$key:$ab"
     done
    done
   done;;
  full)
   # 217 stock A. Flight legs 01..56 and continuous cut-through 01..05.
   order31 fullq2:a:all:2:A:A;;
  single)
   for group in ${SLOTS:-SEA M03};do
    for f in 11 01 12 02;do
     for o in ABBA BAAB;do order31 "lv${f}${group}:nora:${f:0:1}:${f:1:1}:$group:$o";done
    done
   done;;
esac
