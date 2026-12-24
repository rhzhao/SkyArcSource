#!/bin/bash
set -eu
cd "$K"
export EXE=skyLight2
function fixed_run(){
 local spec="$1"
 local dest="${spec%:*}";dest="${dest%:*}";dest=$D/survey/${dest//:/-}-${spec##*:}
 if [[ ! -e $dest/ok ]];then python3 -B serial.py python3 -B survey.py "$spec";fi
}
if [[ $1 == gate ]];then
 export SS07=1
 for q in 1 2;do
  for label in A:Ss2gate Ss2gate:A; do
   fixed_run "$label:$q:photo:all:safety2"
   fixed_run "$label:$q:time:27,20,21,13,6,7:safety2"
  done
 done
else
 test -e "$D/tickets/ss2" && test ! -e "$D/NO_SUN_SKIP" || exit 1
 export SS07=1
 for q in 1 2;do
  for treatment in Ss2use Ss2lit Ss2dark;do
   for ab in A:$treatment $treatment:A;do
    fixed_run "$ab:$q:photo:all:shield2"
    fixed_run "$ab:$q:time:27,20,21,13,6,7:shield2"
    fixed_run "$ab:$q:stages:27,20,21,13,6,7:shield2"
   done
  done
 done
fi
