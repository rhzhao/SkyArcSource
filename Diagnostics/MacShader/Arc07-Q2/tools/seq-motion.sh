#!/bin/bash
set -eu -o pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
lab=$1
period=$2
binary=$3
start=$4
end=$5
shift 5
points=$(python3 -B -c 'import sys;print(",".join(map(str,range(int(sys.argv[1]),int(sys.argv[2])+1))))' "$start" "$end")
mode=$1
shift
metric=(--warm 0)
test "$mode" = read || exit 1
if [ "$mode" = read ];then
 metric+=(--read)
elif [ "$mode" != time ]; then exit 2
else
 true
fi
python3 -Bu tools/runMotion.py "$lab" "$@" --period "$period" --binary "$binary" --seq --reps 1 --pts "$points" "${metric[@]}"
python3 -Bu tools/seqcheck.py "$lab"
python3 -Bu tools/inspect3.py "$lab"
if [ "$mode" = read ];then
 python3 -Bu tools/audit.py "$lab"
 python3 -Bu tools/imagepairs.py "$lab"
else
 python3 -Bu tools/sequence_comparison.py "$lab"
fi
