#!/bin/bash
set -eu
for f in "$@";do
 d="$H/results/$f/timing"
 test -f "$d/pairs.csv"
 if ! [[ -s "$d/extra-contrast/increment.csv" ]];then
   python3 -B "$B/phone/increment.py" "$d" "$d/extra-contrast" > "$d/increment.log"
 fi
done
