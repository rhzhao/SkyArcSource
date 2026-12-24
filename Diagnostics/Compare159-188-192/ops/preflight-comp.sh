#!/bin/bash
set -euo pipefail
cd "$D/ops"
for v in 188 159 192; do for mode in native balanced; do
   test -f "$D/raw/$v/$mode/run1/photos/valid.json"
done; done
"$RTB/node/bin/node" album.cjs 159
"$RTB/node/bin/node" plates.cjs > "$D/logs/plates.log" 2>&1 &
plates_pid=$!
"$PY" image_stats.py > "$D/logs/ms-all.log" 2>&1 &
stats_pid=$!
"$PY" analyze.py > "$D/logs/preanalyses.log"
wait "$plates_pid"
wait "$stats_pid"
"$PY" compare-groups.py
"$PY" gallery.py --draft
