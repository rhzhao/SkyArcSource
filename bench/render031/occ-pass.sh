#!/bin/bash
set -euo pipefail
cd "$K"
mkdir -p "$D/tickets"
for q in 1 2;do
 grep -E 'unverified 0 .*misjudged 0 .*poisoned false' "$D"/survey/A-A-$q-photo-occreal/occ05-summary*.txt
done
for z in 1:1 0:1 1:2 0:2;do
 p=${z%:*};q=${z#*:}
 path="$D/nora/A-${p}-$q-time-occobs1"
 if [[ ! -f $path/ok ]];then
  EXE=occView OCCMODE=observe OCCTERRAIN=observe python3 -B serial.py python3 -B nora.py A:$p:$q:time:occobs1
 fi
 grep -E 'unverified 0 .*misjudged 0 .*poisoned false' "$path"/occ05-summary*.txt || { touch "$D/NO_OCC_SKIP"; exit 1; }
done
test ! -e "$D/NO_OCC_SKIP"
date > "$D/tickets/frustum"
for q in 1 2;do
 for flag in off skip;do
   if [[ ! -f "$D/survey/A-A-$q-photo-frm$flag/ok" ]];then EXE=occView OCCLOG=1 OCCMODE=$flag python3 -B serial.py python3 -B survey.py "A:A:$q:photo:all:frm$flag";fi
 done
 python3 -B serial.py python3 -B pixel31.py "occp$q" "A-A-$q-photo-frmoff" "A-A-$q-photo-frmskip"
done
