#!/bin/bash
set -eu
cd "$(dirname "$0")"
export D=/Volumes/SkyArcStorage/Diagnostics/Materials211
export TMPDIR=/Volumes/SkyArcStorage/Temp/Materials211
test "$(python3 -B locked.py)" = False
if test ! -e "$D/display3/mac211"; then python3 -B display.py build; fi
# Visible Mac host. First AA collects a single 7 s smoke-test segment.
python3 -B display.py smoke:AA:0:10
grep -q 'interrupted=false' "$D/display3/smoke/log"
python3 -B - <<'PY'
from run import D
import csv
r=list(csv.DictReader((D/'display3/smoke/Documents/SkyTrials/smoke/flight.csv').open()))
assert len(r)>30 and all(int(x['rt'])==1 and int(x['quality'])==2 and float(x['present_s'])>0 for x in r if float(x['t'])>=0)
PY
python3 -B display.py a1:AA:0:09,10,11 b1:M03stable:1:09,10,11 b2:M03stable:1:09,10,11 a2:AA:0:09,10,11
