#!/bin/sh
# Local standalone CPU only. Three new directories, no replacements.
set -eu
cd "$(dirname "$0")"
[ "$PWD" = /Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/D1/r5 ]
[ "$#" -eq 3 ]
for d in "$@"; do
    case "$d" in ''|*[!a-zA-Z0-9]*) exit 2 ;; esac
    test ! -e "$d"
done
[ "$1" != "$2" ] && [ "$2" != "$3" ] && [ "$1" != "$3" ] || exit 2
export TMPDIR="$PWD/tmp" OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
test -d "$TMPDIR"
nice -n 15 python3 -B shared5.py "$1"
(
    cd "$1"
    nice -n 15 python3 -B ../full5.py
    for mode in pilot formal repeat; do
        nice -n 15 python3 -B ../observe5.py "$mode"
        nice -n 15 python3 -B ../raster5.py "$mode"
    done
)
nice -n 15 python3 -B extend5.py "$1" "$2"
(
    cd "$2"
    nice -n 15 python3 -B ../anchors5.py
    for job in focus5 quad5 layers5 alignment5 foliage5; do
        nice -n 15 python3 -B "../$job.py" "$1"
    done
)
nice -n 15 python3 -B register5.py "$1" "$2" "$3"
(
    cd "$3"
    nice -n 15 python3 -B ../proof5.py "$1" "$2"
)
nice -n 15 python3 -B compare5.py "$1" "$2" "$3"
