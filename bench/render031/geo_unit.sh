#!/bin/bash
set -euo pipefail
cd "$K"
if [[ ! -e $D/bin/geo1 ]];then
 python3 -B serial.py bash build.sh geo1 occgeom1 > "$D/logs/build-geo1b" 2>&1
fi
python3 -B serial.py "$D/bin/geo1" apple::geo05 --test-threads=1 > "$D/logs/geo-unit-1" 2>&1
grep -E 'test result: ok\. [1-9]' "$D/logs/geo-unit-1"
bash geo31.sh geo01 2048 1024 0
bash geo31.sh geoD1 2048 1024 1
