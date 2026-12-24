#!/bin/bash
set -eu
until [ -e "$Y/phone/enterC6/valid" ]; do [[ $(date +%s) -lt 1797587800 ]] || exit 1; sleep 3; done
"$PY" -B "$B/phone/window.py" -o "$H/entry-final" "$Y"/phone/enter{A,B,C}{1..6} > "$H/entry-final.log"
"$PY" -B "$B/phone/entry_table.py" "$H/entry-final" > "$H/entry-final/triplets.log"
head -1 "$H/entry-final.log"; cat "$H/entry-final/triplets.log"
