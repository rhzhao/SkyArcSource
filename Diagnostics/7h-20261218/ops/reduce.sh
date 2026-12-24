#!/bin/bash
set -eu
dest="$H/$1"
shift
runs=()
for name in "$@";do test -f "$Y/phone/$name/valid";runs+=("$Y/phone/$name");done
"$PY" "$B/measure.py" -o "$dest" "${runs[@]}" > "$dest.log"
"$PY" "$B/gate.py" "$dest" |tee "$dest/pass.log"
