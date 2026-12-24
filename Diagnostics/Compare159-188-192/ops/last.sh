#!/bin/bash
set -eu
cd "$W"
python3 - <<'CHECK'
from pathlib import Path
import fcntl,os
d=Path(os.environ['D'])
with (d/'ops/device.lock').open('a') as f:
    fcntl.flock(f,fcntl.LOCK_EX)
    for m in ('native','balanced'):
        for k in ('photos','stages','timing'):
            assert (d/'raw/188'/m/'run1'/k/'valid.json').is_file()
CHECK
python3 -u "$D/ops/swap.py" 159 194 193 > "$D/logs/install159.log" 2>&1
python3 -u "$D/ops/capture.py" 159 194 2-photos 1-photos 2-stages 1-stages 2-timing 1-timing > "$D/logs/159.log" 2>&1
