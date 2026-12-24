#!/bin/sh
# Offline GP219v1 only. Do not run a scoring tool or recreate a missing pair.
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1 TMPDIR="$PWD/tmp"
mkdir -p "$TMPDIR"
D=${D:-/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02}
out=${1:?new output directory}
receipts=${2:-evidence/receipts}
mkdir "$out"
for build in 220 221; do
    var=GI
    pair=gi-pair
    if [ "$build" = 221 ]; then var=GC3; pair=m5east; fi
    i="$D/frames/b$build/images"
    for job in 01-GP-d1q1 02-GP-d0q1; do
        rc=0
        python3 -B verify.py --variant "$var" --build "$build" --east --m1-dir "$receipts" \
            --pair-dir "$D/images/b$build/$pair/$job" --out "$out/$build-$job" \
            "$i/epAE/$job" "$i/epGE/$job" "$i/epAC/$job" "$i/epGC/$job" || rc=$?
        # Expected for the frozen data: review or incomplete. Preserve any rollback as an error.
        [ "$rc" = 2 ] || exit 1
    done
done
