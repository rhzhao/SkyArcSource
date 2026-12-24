#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
if [[ "$1" = first ]];then bash tools/diag5.sh dusk day;fi
python3 -Bu tools/math-review.py
for style in norm safe;do
 group=${style}east0
 set --
 if [ "$style" = safe ];then set -- --safe;fi
 python3 -Bu jobs/E1/r3/drive.py "$group" F B1 F --period 0 --pts 574,575,590 "$@"
 python3 -Bu tools/inspect3.py "$group"
 python3 -Bu tools/audit.py "$group"
done
bash tools/afterwards.sh verify roles
