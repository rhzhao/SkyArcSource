#!/bin/bash
set -eu
cd "$W"
python3 -u "$D/ops/swap.py" 192 195 194 > "$D/logs/restore192.log" 2>&1
python3 -u "$D/ops/selftest.py" 192 195 > "$D/logs/repeat192.log" 2>&1
