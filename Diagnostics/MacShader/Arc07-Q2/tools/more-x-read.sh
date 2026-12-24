#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
for arm in "$@"; do
 case "$arm" in
  xlake[01]) first=420; last=449;;
  xeast[01]) first=548; last=579;;
  xlast[01]) first=580; last=610;;
  xold[01]) first=306; last=339;;
  *) exit 1;;
 esac
 [[ ! -e logs/$arm.log ]]
 date
 bash tools/seqx.sh "$arm" "${arm: -1}" x04 "$first" "$last" read XF XD X1 XF >"logs/$arm.log" 2>&1 || { tail -15 "logs/$arm.log"; exit 1; }
 tail -3 "logs/$arm.log"
done
