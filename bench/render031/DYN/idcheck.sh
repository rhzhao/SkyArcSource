#!/bin/bash
set -eu
cd "$K"
unset SKYARC_MOBILE_BUDGET SS07_AUDIT DYN_EXTERNAL_A DYN_REVERSE MAC_FULL DYN_SS_QUICK
export SS07=1 EXE=${EXE:-dynid1} SKYARC_DYN_NOSAVE=1
q=$1;budget=$2;key=$3;target=$4;tag=$5;ord=$6
case "$budget" in desk)export MAC_FULL=1;;restricted)export SKYARC_MOBILE_BUDGET=1;;*)exit 4;;esac
if [[ $q = 2 ]];then export SKYARC_DYN_SIZE=q2;fi
if [[ $ord = rev ]];then export DYN_REVERSE=1;fi
if [[ "$target" == *ext ]]; then export DYN_EXTERNAL_A=1;fi
if [[ "$target" == probe* ]];then export DYN_SS_QUICK=1;else export SKYARC_DYN_OVERLAP=1 SKYARC_DYN_TWICE=1;fi
case "$key" in
 *audit)export SS07_AUDIT=1;;
 AA|Ss2gate) ;;
 *)test -e "$D/tickets/ss2${MAC_FULL:+_mac}" && test ! -e "$D/NO_SUN_SKIP" || exit 5;;
esac
export DYN_SS_SRC="$D/proof/$key"
lab="q$q-$budget-$key-$target-$tag-$ord"
export SKYARC_DYN_OUT="$D/jobs/DYN/out/$lab"
if [[ ! -f $SKYARC_DYN_OUT/failures.txt ]];then
 test ! -e "$SKYARC_DYN_OUT"
 echo "START $lab"
 python3 -B serial.py "$D/bin/$EXE" apple::scene::dyn_world::rebuild::dyn_world_rebuild --ignored --nocapture --exact --test-threads=1 > "$D/jobs/DYN/$lab.log" 2>&1 || test -e "$SKYARC_DYN_OUT/failures.txt"
fi
if grep -q 'invalid certificate' "$D/jobs/DYN/$lab.log";then touch "$D/NO_SUN_SKIP";exit 1;fi
awk -F, '$1=="A:cross"&&$2=="dome-dusk" {print "CHECK", $0}' "$SKYARC_DYN_OUT/pairs.csv"
