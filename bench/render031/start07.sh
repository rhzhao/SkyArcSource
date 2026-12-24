#!/bin/bash
set -eu
cd "$K"
for variant in lim off split_all split_direct split_bounce split_sky probe probe_inv;do
 if [[ ! -e "$D/proof/Sun$variant" ]];then cp -cR "$D/jobs/SUN07/libs/$variant" "$D/proof/Sun$variant";fi
done
export EXE=sight2
for mode in probe probe_inv;do
 DIAG_PREGRADE=1 DIAG_FRAMES=$(python3 -B -c 'print(",".join(str(i) for j in (186,258,429,489,534,588) for i in range(j,j+30)))') python3 -B serial.py python3 -B nora.py "Sun$mode:1:1:photo:diagnose"
 DIAG_PREGRADE=1 python3 -B serial.py python3 -B survey.py "Sun$mode:Sun$mode:1:photo:27,21,20,23,24,13,7,6:diagnose"
done
for key in A Sunlim Sunoff Sunsplit_all Sunsplit_direct Sunsplit_bounce Sunsplit_sky A;do
 i=$((1+${i:-0}));python3 -B serial.py python3 -B nora.py "$key:1:1:stages:solar$i"
done
