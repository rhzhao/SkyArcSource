#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD/tmp
run() {
 echo "begin $1 $(date +%T)"
 name=$1
 shift
 test ! -f "logs/$name.log"
 python3 -Bu tools/slot.py "$name" "$@" >"logs/$name.log" 2>&1 || { tail -9 "logs/$name.log";exit 1; }
 echo "end $name $(date +%T)"
}
for x in "$@"; do
 case "$x" in
  old) run previousChain bash tools/serial-post.sh;;
  ree) run checkIntervals python3 -B tools/check-route.py;;
  es) run planFour bash jobs/E1/r4/replay.sh offline;;
  ne) run reFrost bash jobs/E2/r3/selftest.sh;;
  va) run beforeFlight python3 -Bu tools/screen-verify.py;;
  xproof) run crossX bash jobs/X/repair/main.sh q2x{0,1} q2xi{0,1} t2x{0,1}{up,down} t2xi{0,1}{up,down} motionx{0,1} seqx{0,1} seqxi{0,1};;
  *) exit 2;;
 esac
done
