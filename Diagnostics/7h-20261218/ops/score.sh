#!/bin/bash
set -eu
dst="$H/$1"
shift
runs=()
for family in "$@"; do
  for folder in "$Y/phone/$family"Fly[0-9]* "$Y/phone/$family"Phase[0-9]* "$Y/phone/$family"Fixed[0-9]*;do
    if [[ -f "$folder/valid" ]];then runs+=("$folder"); fi
  done
done
"$PY" "$B/measure.py" -o "$dst" "${runs[@]}" >"$dst.log"
"$PY" "$B/gate.py" "$dst" |tee "$dst/pass.log"
