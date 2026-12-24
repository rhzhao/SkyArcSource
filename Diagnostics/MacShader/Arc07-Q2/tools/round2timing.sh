#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
pts=218,268,291,306,316,322,336,341,413,471,512,539,545,554,563,576,582,588,608
group=$1
period=$2
case $group in
 a) tags=(F F a_R2N a_R2W a_R2C a_R2P F a_W1 a_P1 F);;
 b) tags=(F F W0 W1 F Wbn Wb Wn Wm F Bm B1 F);;
 *) exit 2;;
esac
prefix=t2$group$period
for order in up down; do
 armnames=()
 if [ "$order" = up ]; then armnames=("${tags[@]}");else
 for ((i=${#tags[@]}-1;i>=0;i--));do armnames+=("${tags[i]}"); done
 fi
 python3 -Bu tools/run3.py "$prefix$order" "${armnames[@]}" --pts "$pts" --period "$period" --binary native03
done
python3 -Bu tools/stats.py "$prefix" "${prefix}up" "${prefix}down"
python3 -Bu tools/inspect3.py "${prefix}up" "${prefix}down"
