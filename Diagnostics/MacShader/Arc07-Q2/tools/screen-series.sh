#!/bin/bash
set -eu -o pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD/tmp
for k in "$@";do
 for period in 0 1; do
  series=seq$k$period
  case $k in
  a) tech=(a_R2N a_R2W a_R2C a_W1);;
  b) tech=(W0 W1 B1 Bm);;
  c) tech=(C2n C2 C2help);;
  d) tech=(DB0 DB DR DN);;
  xi) tech=(XI0 XI XI2);;
  x) tech=(XB XC XD X1 X2);;
  wide) tech=(A0 A1 a_P1 a_W1)
    # The first round supplied a daylight-only A0 control. Do not label a dusk copy as A0.
    if [ "$period" = 1 ];then tech=(A1 a_P1 a_W1);fi;;
  low) tech=(Wn Wm Wbn Wb);;
  narrow) tech=(a_R2P a_R2C);;
  *) exit 1;;
  esac
  ref=F; worker=tools/seq.sh;bin=native03
  if [ "$k" = x ];then ref=XF;worker=tools/seqx.sh;bin=x04;fi
  arms=("$ref" "$ref")
  for method in "${tech[@]}";do arms+=("$method" "$ref");done
  for ((i=${#tech[@]}-1;i>=0;i--));do arms+=("${tech[i]}" "$ref");done
  arms+=("$ref")
  echo "begin $series ${arms[*]} $(date +%T)"
  logfile=logs/"$series".log
  test ! -f "$logfile"
  bash "$worker" "$series" "$period" "$bin" 211 610 time "${arms[@]}" > "$logfile" 2>&1 || { tail -10 "$logfile";exit 1; }
  python3 -Bu tools/continuous_pairs.py "$series"
 done
done
