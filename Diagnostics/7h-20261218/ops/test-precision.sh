#!/bin/bash
set -eu
k=$1
"$PY" -B "$B/derivatives.py" "$H/derivatives$k" "$Y/ship5/variants/D.metal" 06 07 --precision >"$H/ops/derivatives$k.log" 2>&1 || { tail -14 "$(ls -t "$H/derivatives$k/"*.log|head -1)"|cut -c1-680;exit 1; }
cut -d, -f1-8 "$H/derivatives$k/results.csv"
