#!/bin/bash
set -euo pipefail
cd "$K"
export EXE=${EXE:-geo1} GEOMODE=observe GEO_SEG=$2 GEO_MINGAP=$3 GEO_GROUP=8
label=$1
dsk=$4
if [[ "$dsk" == 1 ]];then export MAC_FULL=1;fi
for k in 11 01 12 02;do
 p=${k:0:1};q=${k:1}
 if [[ $q == 1 ]];then export DIAG_SPATIAL=1;else unset DIAG_SPATIAL;fi
 path="$D/nora/A-$p-$q-time-$label"
 if [[ ! -f $path/ok ]];then python3 -B serial.py python3 -B nora.py "A:$p:$q:time:$label";fi
 python3 -B -c "import geo31 as g;g.one(g.Path('$path'),$2,$3,$4)"
done
for q in 1 2;do
 if [[ $q == 1 ]];then export DIAG_SPATIAL=1;else unset DIAG_SPATIAL;fi
 path="$D/survey/A-A-$q-photo-$label"
 if [[ ! -f $path/ok ]];then python3 -B serial.py python3 -B survey.py "A:A:$q:photo:all:$label";fi
done
python3 -B geo31.py "$label" "$2" "$3" "$4"
