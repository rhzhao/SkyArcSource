#!/bin/bash
set -eu
cd "$K"
export SKYARC_DYN_NOSAVE=1 EXE=${EXE:-dynlight3} SS07=1
shader=$1; phase=$2; q=$3; order=$4
if [[ $shader == *audit ]];then export SS07_AUDIT=1;fi
if [[ $shader = *use || $shader = *dark || $shader = *lit ]];then
 test ! -e "$D/NO_SUN_SKIP";test -e "$D/tickets/ss2"
fi
export DYN_SS_SRC=$D/proof/$shader
if [[ $order = reverse ]];then export DYN_REVERSE=1; fi
label=q$q-$shader-$phase-$order
bash DYN/suite.sh "$label"
log=$D/jobs/DYN/$label.log
if grep -q 'invalid certificate' "$log";then touch "$D/NO_SUN_SKIP";exit 1;fi
test -e "$D/jobs/DYN/out/$label/failures.txt"
python3 -B DYN/dyncheck.py "$label"
