#!/bin/bash
set -eu
cd "$(dirname "$0")"
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
shasum -a 256 -c artifacts.sha256
python3 -B lock.py
out="$(mktemp -d "$TMPDIR/full-replay-XXXXXXXX")"
echo "Verification records: $out"
for check in gate binding wall c1 handoff
do
    python3 -B "${check}_replay.py" > "$out/$check-results.json"
    cmp "$out/$check-results.json" "$check-results.json"
    echo "Reproduced $check results"
done
python3 -B lock.py
echo 'Confirmed all recorded findings, including the blockers. This is an offline replay only.'
