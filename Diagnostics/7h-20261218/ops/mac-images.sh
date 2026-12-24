#!/bin/bash
set -eu
for spec in 'rgpu image ARWUIZ 01,09,10,11,23,25,37,51' 'pulse image AVZ 14,28,42,56' 'flyDay motion ADT78Z 03,06,07,11,17,20,21,25' 'flyTwilight motion ABZ 29,34,35,38,39' 'flyNight motion ANZ 48,49,54' 'grove motion AGHCZ 06,20,34,48' 'fold image ADPSKZ 06,07,11,14,20,21,25,28'; do
    set -- $spec
    bash "$B/run.sh" "$@" > "$H/ops/mac-$1.log" 2>&1
    "$PY" "$Z/diff.py" "$Y/$1"
    date
done
