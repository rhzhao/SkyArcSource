#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
for batch in "$@"; do
 case $batch in
  confirm1) cmp=(A0:A1 A1:B1);;
  r1x) cmp=(XB:XC XC:XD XD:X1 XB:X1);;
  t2a[01]) cmp=(a_R2N:a_R2P a_R2P:a_R2W a_R2W:a_R2C a_R2N:a_R2C a_P1:a_W1 a_W1:a_R2C);;
  t2solo[01]) cmp=(a_R2W:a_R2C a_W1:a_R2C a_R2H:a_R2C a_R2G:a_R2C);;
  t2b[01]) cmp=(W0:W1 Wbn:Wb Wn:Wm W1:B1 Wb:Bm);;
  t2c[01]) cmp=(C2n:C2 C2helpn:C2help);;
  t2d[01]) cmp=(DB0:DB DR0:DR DN0:DN);;
  t2s[01]) cmp=(C2skyn:C2sky C2trimn:C2trim C2walln:C2wall C2sean:C2sea);;
  t2e[01]) cmp=(a_R2C:e_a_R2C);;
  t2xi[01]|seqxi[01]) cmp=(XI0:XI XI0:XI2 XI:XI2);;
  t2x[01]) cmp=(XB:XD XC:XD XD:X1 XD:X2 X1:X2 XB:XC XB:X1 XB:X2);;
  seqhelp[01]) cmp=(C2helpn:C2help);;
  seqx[01]) cmp=(XB:XD XB:XC XC:XD XD:X1 XD:X2 X1:X2 XB:X1 XB:X2);;
  seqa[01]) cmp=(a_R2N:a_R2C a_R2W:a_R2C a_W1:a_R2C a_R2N:a_R2W);;
  seqb[01]) cmp=(W0:W1 W1:B1 Bm:B1);;
  seqc[01]) cmp=(C2n:C2);;
  seqd[01]) cmp=(DB0:DB);;
  seqwide1) cmp=(a_P1:a_W1 A1:a_W1);;
  seqwide0) cmp=(A0:A1 a_P1:a_W1 A1:a_W1);;
  seqlow[01]) cmp=(Wn:Wm Wbn:Wb);;
  *) echo "no contrast $batch"; exit 1;;
 esac
 python3 -Bu tools/within.py "$batch" "${cmp[@]}"
done
