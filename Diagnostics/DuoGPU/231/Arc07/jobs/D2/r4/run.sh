#!/bin/zsh
# About 30 s: rehash of 16 GB, 8 threads. runs.txt is frozen, later maclab folders are ignored.
set -euo pipefail
cd "${0:A:h}"; export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
python3 -B prep.py > check/build.log 2>&1
python3 -B scan.py > check/scan.log & a=$!
python3 -B controls.py > check/controls.log & b=$!
nice ./track > check/track.log & c=$!
wait $a; wait $b; wait $c
python3 -B study.py > check/study.log
python3 -B extract.py > check/extract.log
# Later runs i01-i04, reported apart. Needs those folders to be complete.
python3 -B supplement.py > check/supplement.log
python3 -B validate.py > check/validate.log
python3 -B main_glass.py > check/main_glass.log
