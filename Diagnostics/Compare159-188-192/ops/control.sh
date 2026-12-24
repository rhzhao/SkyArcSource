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
            assert (d/'raw/159'/m/'run1'/k/'valid.json').is_file()
CHECK
python3 -u "$D/ops/capture.py" 159 194 2-photos-full 2-stages-full 2-timing-full > "$D/logs/159-full.log" 2>&1
python3 -u "$D/ops/selftest.py" 159 194 > "$D/logs/repeat159.log" 2>&1
