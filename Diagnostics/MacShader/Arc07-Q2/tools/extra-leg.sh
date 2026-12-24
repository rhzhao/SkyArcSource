#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
for k in "$@"; do
 case "$k" in
  a) arms=(F F a_R2N F a_R2W F a_R2C F a_W1 F a_W1 F a_R2C F a_R2W F a_R2N F F); bin=native03; driver=tools/seq.sh;;
  x) arms=(XF XF XB XF XD XF X1 XF X1 XF XD XF XB XF XF);bin=x04; driver=tools/seqx.sh;;
  *) exit 1;;
 esac
 for period in 0 1; do
  lab=rep$k$period
  file="logs/$lab.log"
  test ! -f "$file"
  echo "begin $lab ${arms[*]} $(date +%T)"
  bash "$driver" "$lab" "$period" "$bin" 211 610 time "${arms[@]}" >"$file" 2>&1 || { tail -15 "$file";exit 1; }
  python3 -Bu tools/continuous_pairs.py "$lab"
 done
 python3 -Bu tools/slot.py "recheck$k" bash tools/extra-post.sh "$k"
 echo "done rep$k $(date +%T)"
done
