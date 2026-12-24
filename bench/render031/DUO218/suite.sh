#!/bin/bash
# Explicit one-off deployments only. No installation or mode persistence.
set -euo pipefail
cd "$K"
set -o noclobber
unit=$1;shift
case "$unit" in
 A1) set -- refT1:nora:1:1:A:AAAA dSE1:nora:1:1:SEA:ABBA dSE2:nora:1:1:SEA:BAAB;;
 A0) set -- refT0:nora:0:1:A:AAAA sSE1:nora:0:1:SEA:BAAB sSE2:nora:0:1:SEA:ABBA;;
 B1) set -- dRepeat1:nora:1:1:A:AAAA dRepSE1:nora:1:1:SEA:BAAB dRepSE2:nora:1:1:SEA:ABBA;;
 B0) set -- sRepeat1:nora:0:1:A:AAAA sRepSE1:nora:0:1:SEA:ABBA sRepSE2:nora:0:1:SEA:BAAB;;
 Q1) set -- dHq1:nora-photos:1:2:SEA:ABA dHq2:photos:1:2:SEA:ABA:24 dHq3:nora:1:2:A:AA dHq4:nora:1:2:SEA:ABBA dHq5:nora:1:2:SEA:BAAB;;
 Q0) set -- sHq1:nora-photos:0:2:SEA:ABA sHq2:photos:0:2:SEA:ABA:10 sHq3:nora:0:2:A:AA sHq4:nora:0:2:SEA:BAAB sHq5:nora:0:2:SEA:ABBA;;
 L1) set -- dLakeN:timing:1:1:A:AAAA:24 dLake1:timing:1:1:SEA:ABBA:24 dLake2:timing:1:1:SEA:BAAB:24 dLakeV:stages:1:1:SEA:ABA:24;;
 L0) set -- sLakeN:timing:0:1:A:AAAA:10 sLake1:timing:0:1:SEA:BAAB:10 sLake2:timing:0:1:SEA:ABBA:10 sLakeV:stages:0:1:SEA:ABA:10;;
 G1) set -- dStats1:nora-stages:1:1:SEA:ABBA dStats2:nora-stages:1:1:SEA:BAAB;;
 G0) set -- sStats1:nora-stages:0:1:SEA:BAAB sStats2:nora-stages:0:1:SEA:ABBA;;
 Z1) set -- dS1:shock:1:1:A:AA sS1:shock:0:1:A:AA dTop1:nora-photos:1:1:M03:ABBA sTop1:nora-photos:0:1:M03:ABBA dJoint1:nora-photos:1:1:B:ABBA sJoint1:nora-photos:0:1:B:ABBA;;
 T1) set -- dRoute1:timing:1:1:A:A sRoute1:timing:0:1:A:A;;
 T2) set -- tw2:photos:2:1:SEA:ABA nt2:photos:3:1:SEA:ABA;;
 *) test $# -ge 1;;
esac
python3 -B serial.py bash DUO218/queue.sh "$@" > "$D/duo-now/suite-$unit.txt" 2>&1
