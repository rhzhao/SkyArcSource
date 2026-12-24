#!/bin/bash
set -euo pipefail
cd "$K"
export EXE=depth1
for z in 11 01 12 02;do
 p=${z:0:1};q=${z:1:1}
 path=$D/nora/A-$p-$q-time-d05obs
 if [[ ! -f "$path/ok" ]];then
    DEPTH05=observe+check+all python3 -B serial.py python3 -B nora.py "A:$p:$q:time:d05obs"
 fi
 python3 -B DEPTH05/check31.py "$path" observe
done
for m in nullrun null;do
 for q in 1 2;do
  path=$D/survey/A-A-$q-photo-ind_$m
  if [[ ! -f $path/ok ]];then
   DEPTH05=$m python3 -B serial.py python3 -B survey.py "A:A:$q:photo:all:ind_$m"
  fi
  grep -q 'poisoned false disabled None' "$path/log"
  python3 -B serial.py python3 -B pixel31.py ind${m}q$q A-A-$q-photo-hilloff A-A-$q-photo-ind_$m
 done
done
