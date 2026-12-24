#!/bin/bash
set -euo pipefail
python3 -B - "$H/ops/device.lock" <<'PY'
import fcntl,sys
with open(sys.argv[1],'a') as f: fcntl.flock(f,fcntl.LOCK_EX)
PY
if ! test -f "$Y/phone/$1/valid"; then echo "prior run invalid or incomplete $1";exit 1;fi
python3 -B "$B/phone/batches.py" "$H/ops/$2.jobs" "$3"
