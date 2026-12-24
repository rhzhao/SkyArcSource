#!/bin/sh
set -eu
cd "$(dirname "$0")"
test "$PWD" = /Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r6
test -d /Volumes/SkyArcStorage && test -d "/Volumes/VOL 2026"
test "$#" = 2 && test "$1" != "$2"
for name in "$@"; do
    case "$name" in *[!A-Za-z0-9]*|'') exit 2 ;; esac
    test ! -e "$name" && test ! -L "$name" || exit 3
done
export TMPDIR="$PWD/tmp" OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
test -d "$TMPDIR"
shasum -a 256 -c predata.sha256
printf '%s  %s\n' 5b7f7ddbbfe4e9d38915ba09727e917c78f30adf5039a53c7176ebc2c9e8d2ef ../../../maclab/normal6-result-lock.sha256 | shasum -a 256 -c -
nice -n 15 python3 -B core6.py "$1"
(cd "$1" && nice -n 15 python3 -B ../tests6.py)
nice -n 15 python3 -B read6.py "$2"
(
    cd "$2"
    for job in compare6 solve6 audit6 summarize6 endpoints6; do
        nice -n 15 python3 -B "../$job.py"
    done
)
nice -n 15 python3 -B match6.py "$1" "$2"
