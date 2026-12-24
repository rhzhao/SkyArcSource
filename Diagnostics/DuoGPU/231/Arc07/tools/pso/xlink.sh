#!/bin/bash
set -eu
export TMPDIR="$PWD/tmp"
bash tools/pso/setup.sh tools/pso/xlink.rs -o tmp/xlink
for i in x1 x2-day x2-dusk x3; do
  case "$i" in
   x1) a=jobs/X1/metal/X1-daylight.metal ;;
   x2-day) a=jobs/X2/out/x2_daylight.metal ;;
   x2-dusk) a=jobs/X2/out/x2_clear_dusk.metal ;;
   x3) a=jobs/X3/ios-compile/x3_prototype_v2.metal ;;
  esac
  shasum -a 256 "$a" > "tools/pso/$i.log"
  rc=0
  tmp/xlink "${i%-*}" "$a" >> "tools/pso/$i.log" 2>&1 || rc=$?
  echo "$i exit $rc" | tee -a "tools/pso/$i.log"
done
