#!/bin/bash
# One execution per time box. Release the lock immediately at the end of each batch list.
set -euo pipefail
sec=$(( $1 - $(date +%s) ))
if [[ $sec -gt 0 ]]; then sleep "$sec"; fi
[[ $(date +%s) -lt $2 && ! -f "$H/ops/stop" ]]
test -f "$Y/phone/$4/valid"
test -f "$H/ops/$3.jobs"
python3 -B "$B/phone/batches.py" "$H/ops/$3.jobs" "$2"
