#!/bin/bash
set -eu
cd "$D/ops"
"$PY" analyze.py --final >../logs/measured.txt
"$PY" equal.py
[ "$(wc -l < "$DEL/data/matched-poses.csv")" -eq 57 ]
[ "$(wc -l < "$DEL/data/matched-runs.csv")" -eq 3 ]
"$PY" confidence.py
"$PY" compare-groups.py
"$PY" publish.py
"$PY" compare-clock.py
"$PY" timeline.py
"$PY" portable.py
"$PY" bounds-fps.py
"$PY" recheck.py --final
"$PY" compare-table.py
"$PY" extra-data.py
"$PY" inputs.py
"$PY" paired.py
"$PY" sensitivity.py
"$PY" exact.py --final
"$PY" draft.py --final
"$PY" compare-summary.py --final
"$RTB/node/bin/node" report.cjs
"$PY" gallery.py --final
"$RTB/node/bin/node" test-gallery.cjs --final
"$PY" evidence.py
"$PY" final-check.py
"$RTB/node/bin/node" validate-bundle.cjs
"$RTB/node/bin/node" check-more.cjs
"$RTB/node/bin/node" shadow-test.cjs
df -h /Volumes/SkyArcStorage
