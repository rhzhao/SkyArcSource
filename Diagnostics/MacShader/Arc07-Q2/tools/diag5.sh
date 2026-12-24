#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
J=jobs/E1/r3
phases=("$@")
for phase in "${phases[@]}";do
case "$phase" in
build) python3 -Bu tools/slot.py fixHost5 bash "$J/replay.sh";;
clamp) python3 -Bu tools/slot.py verifyMacPeriod bash tools/verify-private.sh fixed;;
fail) python3 -Bu tools/mac-math-faults.py;;
day|dusk)
 period=0
 if [ "$phase" = dusk ];then period=1; fi
 for style in norm safe;do
  set --
  if [ "$style" = safe ];then set -- --safe;fi
  group=${style}5$period
  python3 -Bu "$J/drive.py" "$group" F a_R2C a_W1 a_R2W B1 Bm C2 C2helpn C2help XI XI2 F --period "$period" --pts 211,300,314,325,344,425,490,523,534,540,550,558,565,575,590,610 "$@"
  python3 -Bu tools/inspect3.py "$group"
  python3 -Bu tools/audit.py "$group"
  python3 -Bu tools/imagepairs.py "$group"
 done
 ;;
*) exit 1;;
esac
done
