#!/bin/zsh
set -eu
cd "${0:a:h}"
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1 VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
exec nice -n 10 /Volumes/SkyArcStorage/Workspace/SkyArcEngine/.local/py128/bin/python3 -B -u replay.py "$@"
