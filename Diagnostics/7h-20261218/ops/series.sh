#!/bin/bash
set -eu
family=$1; shift
"$PY" -B "$B/phone/report_batches.py" "$H/ops/$family.jobs" "$Y/phone" "$H/results/$family-$1" "${@:2}"
