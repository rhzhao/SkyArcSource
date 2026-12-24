#!/bin/bash
# Stock Mac AS footprint. Spatial upscaling is part of every q1 GPU command.
set -euo pipefail
cd "$K"
export EXE=${EXE:-skyLight3} MAC_FULL=1 CAL=1
function arm_quality(){
 if [[ "$1" == 1 ]];then export DIAG_SPATIAL=1;else unset DIAG_SPATIAL;fi
}
function fixed_case(){
 local folder=${1%:*};folder=${folder%:*};folder=$D/survey/${folder//:/-}-${1##*:}
 if [[ ! -e $folder/ok ]];then python3 -B serial.py python3 -B survey.py "$1";fi
}
function track_case(){
 local folder=$D/nora/${1//:/-}
 if [[ ! -e $folder/ok ]];then python3 -B serial.py python3 -B nora.py "$1";fi
}
function flight_cmp(){
 local p=$1 q=$2 pass=$3 order=$4 group=desk${1}q${2}r${3}
 local empty="${group}same:A:A:$p:$q:time:$order" cmp="${group}cross:A:B:$p:$q:time:$order"
 if [[ $order = ABBA ]];then
  seq=("$empty" "$cmp")
 else
  seq=("$cmp" "$empty")
 fi
 python3 -B serial.py env EXCLUSIVE217=1 python3 -B block.py "${seq[@]}"
}
case "$1" in
 timings)
 for r in 0 1;do
  for k in ${MACPERIODS:-11 01 12 02 21 31 22 32};do
   p=${k:0:1};q=${k:1}; arm_quality "$q"
   for order in ABBA BAAB;do
    if [[ $r == 1 && $p -gt 1 ]];then break;fi
    flight_cmp "$p" "$q" "$r" "$order"
   done
  done
 done;;
 photos)
 for q in 1 2;do arm_quality "$q"
  for ab in A:B B:A;do
   fixed_case "$ab:$q:photo:all:desk01"
   fixed_case "$ab:$q:motion:28,14:desk01"
   fixed_case "$ab:$q:weather:6,7,10,13,14,20,21,24,27,28:desk01"
  done
 done;;
 stages)
 for k in 11 01 12 02;do
  p=${k:0:1};q=${k:1}; arm_quality "$q"
  for treatment in A B;do track_case "$treatment:$p:$q:stages:desk01";done
  if [[ $p == 1 ]];then
   for treatment in Sunoff Sunsplit_all Sunsplit_direct Sunsplit_sky Sunsplit_bounce;do
    if [[ -d $D/proof/$treatment ]];then track_case "$treatment:$p:$q:stages:desk01";fi
   done
  fi
 done;;
 sun)
 export SS07=1 SS07_AUDIT=1
 tag=${2:-dsobs1}
 for k in 11 01 12 02;do
  p=${k:0:1};q=${k:1}; arm_quality "$q"
  track_case "Ss2audit:$p:$q:time:$tag"
  python3 -B SS07/audit.py "$D/nora/Ss2audit-$p-$q-time-$tag"
 done
 for q in 1 2;do arm_quality "$q"
  fixed_case "Ss2audit:Ss2audit:$q:photo:all:$tag"
  python3 -B SS07/audit.py "$D/survey/Ss2audit-Ss2audit-$q-photo-$tag"
 done;;
 pilot)
 arm_quality 1;fixed_case 'A:B:1:photo:27,20,21,6,7,13,41,55:dsprobe'
 for k in 01 12 31;do p=${k:0:1};q=${k:1};arm_quality "$q";track_case "A:$p:$q:time:dsprobe";done;;
 *)echo "choose timings, stages, photos, sun or pilot" >&2;exit 2;;
esac
