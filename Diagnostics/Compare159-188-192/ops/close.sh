#!/bin/bash
set -eu
cd "$W"
bash "$D/ops/finalize-device.sh"
python3 -u "$D/ops/capture.py" 192 195 1-stages-closing 2-stages-closing 1-timing-closing 2-timing-closing > "$D/logs/192-closing.log" 2>&1
python3 -u "$D/ops/readback.py" 195
