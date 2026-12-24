#!/bin/bash
set -eu
cd "$W"
python3 - <<'CHECK'
from pathlib import Path
import fcntl,os
with (Path(os.environ['D'])/'ops/device.lock').open('a') as f:
    fcntl.flock(f,fcntl.LOCK_EX)
CHECK
for mode in native balanced; do
  test -f "$D/raw/192/$mode/run1/timing/valid.json"
done
python3 -u "$D/ops/capture.py" 192 192 1-stages-hot 2-stages-hot > "$D/logs/192-hot.log" 2>&1
python3 -u "$D/ops/swap.py" 188 193 192 > "$D/logs/install188.log" 2>&1
python3 -u "$D/ops/capture.py" 188 193 2-photos 1-photos 1-stages 2-stages 1-timing 2-timing > "$D/logs/188.log" 2>&1
