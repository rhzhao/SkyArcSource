#!/bin/bash
# One manually initiated, finite capture set after the on-device baseline only.
set -euo pipefail
cd "$(dirname "$0")"
. ./env.sh
b=221
im="$D/frames/b$b/images"
flight() { python3 -Bu flight.py "$b" "$@"; }
check() { python3 -B quality.py "$b" "$@"; }
case "$1" in
 reference)
  flight nora01b nora-photos A:1:1 A:0:1 --motion 251-280
  flight nora02 nora-photos A:0:1 A:1:1 --motion 489-518
  flight nora03 nora-photos A:1:1 A:0:1 A:0:1 A:1:1
  flight nora04 nora-photos A:0:1 A:1:1 --motion 186-215
  check noraBase --base nora01b nora02 nora03 nora04
 ;;
 vobserve)
  flight vsFixed photos VS:1:1 VS:0:1
  check vsFixed --base fixed01 --compare vsFixed --min 1
  flight VS01 nora-photos VS:1:1 VS:0:1
  check VS01 --base nora01b nora02 nora03 nora04 --compare VS01
  python3 -B shotgate.py 221 full-v
  flight voProof nora-stages VO:0:1 VO:1:1
  python3 -B checkv.py 221 evV1
  python3 -B shotgate.py 221 vproof
 ;;
 planes)
  for p in AE GE AC GC; do
   flight "ep$p" nora-photos GP:1:1 GP:0:1 --plane "${p:0:1}-${p:1:1}" --east
  done
 ;;
 fixedplanes)
  for p in AE GE AC GC; do
   flight "cp$p" photos GP:1:1:21 GP:0:1:07 --plane "${p:0:1}-${p:1:1}"
  done
 ;;
 *) echo 'unknown set'; exit 2;;
esac
