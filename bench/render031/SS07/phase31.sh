#!/bin/bash
# All rendering waits on the same bench lock; refuse renaming an unsealed trace.
set -eo pipefail
cd "$K"
scope=$1
shift
unset MAC_FULL SS07_AUDIT SS07_WINNERS SS07_FAIL DIAG_SETTLE DIAG_PREGRADE EXCLUSIVE217
case "$scope" in desk) export MAC_FULL=1 EXE=skyLight3;key=ss2_mac;tag=sl31D;;
 reduced) export EXE=skyLight2;key=ss2;tag=sl31R;;
 *)exit 2;;esac
export BX="$EXE"
function fixedcase {
 local a=$1 b=$2 mode=$3 ids=$4 str=$5
 local folder="$D/survey/$a-$b-$q-$mode-$str"
 test ! -e "$D/NO_SUN_SKIP"
 if ! test -f "$folder/ok";then
  python3 -B serial.py env SS07=1 python3 -B survey.py "$a:$b:$q:$mode:$ids:$str"
 fi
}
function quick {
 python3 -B serial.py env EXCLUSIVE217=1 python3 -B choose.py "$@"
}
for rank in "$@";do
 case "$rank" in
  verify)python3 -B serial.py python3 -B ssrelease.py "$scope";continue;;
  brief|stage|photos|nora|basis|direct) ;;
  *)exit 2;;
 esac
 test -s "$D/tickets/$key" && test ! -e "$D/NO_SUN_SKIP" || exit 1
 for q in 1 2;do
  if [[ $q == 1 ]];then export DIAG_SPATIAL=1;else unset DIAG_SPATIAL;fi
  case "$rank" in
  brief)
   for order in ABBA BAAB;do
    null="${tag}ctl1q${q}:s2sun_null:1:$q:time:$order"
    real="${tag}two1q${q}:s2sun:1:$q:time:$order"
    if [[ $order == ABBA ]];then quick "$null" "$real";else quick "$real" "$null";fi
   done;;
  basis)
   for x in Ss2use Ss2gate;do
    fixedcase A "$x" photo all "${tag}still"
    fixedcase "$x" A photo all "${tag}still"
   done;;
  photos)
   for x in Ss2lit Ss2dark;do
    fixedcase A "$x" photo all "${tag}still"
    fixedcase "$x" A photo all "${tag}still"
   done;;
  stage)
   for x in Ss2use Ss2dark Ss2lit;do
    for mode in stages time;do
     fixedcase A "$x" "$mode" 27,20,21,13,6,7,24,10 "${tag}focus"
     fixedcase "$x" A "$mode" 27,20,21,13,6,7,24,10 "${tag}focus"
    done
   done;;
  nora)
   for order in BAAB ABBA;do
    quick "${tag}ctl0q${q}:s2sun_null:0:$q:time:$order" "${tag}two0q${q}:s2sun:0:$q:time:$order"
   done;;
  direct)
   for sel in s2gate s2costsun s2dark s2lit;do
    for order in ABBA BAAB;do
     quick "${tag}${sel}1q${q}:$sel:1:$q:time:$order"
    done
   done;;
  esac
 done
done
