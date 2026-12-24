#!/bin/bash
set -euo pipefail
periods=03,06,07,09,11,17,20,21,23,25
for t in "motion3 motion ASGWCZ" "cost3 time ASGWC" "cost4 time CWGSA"; do
    echo "$(date) $t"
    bash "$B/recheck.sh" day $t "$periods"
done
