#!/bin/bash
# Run validated tags only after their GL/Metal gates. Use the same 19 holdout poses.
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
prefix=$1
period=$2
binary=$3
shift 3
tags=("$@")
pts=218,268,291,306,316,322,336,341,413,471,512,539,545,554,563,576,582,588,608
test "${tags[0]}" = "${tags[${#tags[@]}-1]}"
for order in up down;do
 armnames=()
 if [ "$order" = up ];then armnames=("${tags[@]}");else
 for ((i=${#tags[@]}-1;i>=0;i--));do armnames+=("${tags[i]}");done
 fi
 python3 -Bu tools/run4.py "$prefix$order" "${armnames[@]}" --pts "$pts" --period "$period" --binary "$binary"
done
python3 -Bu tools/stats.py "$prefix" "${prefix}up" "${prefix}down"
if [[ "$binary" = native* ]];then
 python3 -Bu tools/inspect3.py "${prefix}up" "${prefix}down"
fi
