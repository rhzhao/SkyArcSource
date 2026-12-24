#!/bin/bash
set -eu -o pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
lab=$1
period=$2
binary=$3
shift 3
pts=${POINTS:-211,300,314,325,344,425,490,523,534,540,550,558,565,575,590,610}
if [[ "$binary" = native* ]]; then
 python3 -Bu tools/run5.py "$lab" "$@" --period "$period" --binary "$binary" --pts "$pts" --read
 python3 -Bu tools/inspect3.py "$lab"
else
 python3 -Bu tools/run5.py "$lab" "$@" --period "$period" --binary "$binary" --pts "$pts" --read --taps
fi
python3 -Bu tools/audit.py "$lab"
python3 -Bu tools/imagepairs.py "$lab"
