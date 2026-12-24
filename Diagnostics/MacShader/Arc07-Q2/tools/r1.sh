#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
function run_mac_batch() {
  local batch=$1
  echo "$batch" >&2
  python3 -Bu tools/run.py "$@" >"logs/$batch-series.log" 2>&1 || { tail -16 "logs/$batch-series.log"; exit 1; }
  tail -2 "logs/$batch-series.log"
}
run_mac_batch q1b F F Pcopy P1B AW AP A0 A1 B0 B1 Bm C1 CH D0 D1 F --read
run_mac_batch t1a F F Pcopy P1B A0 A1 B0 B1 Bm F C1 CH D0 D1 F
run_mac_batch t1b F D1 D0 CH C1 F Bm B1 B0 A1 A0 P1B Pcopy F F
run_mac_batch q1x XF XB XC XD X1 XN XF --binary x01 --read --taps
run_mac_batch t1x XF XB XC XD X1 XF X1 XD XC XB XF --binary x01
