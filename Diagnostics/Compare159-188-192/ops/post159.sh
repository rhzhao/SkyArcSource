#!/bin/bash
set -eu
cd "$W"
python3 - <<'PY'
import os
from pathlib import Path
d=Path(os.environ['D'])/'raw/159'
for folder in ['native/full/timing','native/repeat/photos','balanced/repeat/photos']:
    assert (d/folder/'valid.json').is_file(),folder
PY
python3 -u "$D/ops/capture.py" 159 194 1-timing-sunset2-2 > "$D/logs/159-sunset2.log" 2>&1 || { tail -14 "$D/logs/159-sunset2.log"; exit 1; }
tail -3 "$D/logs/159-sunset2.log"
bash "$D/ops/close.sh"
