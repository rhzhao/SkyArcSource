#!/bin/zsh
set -euo pipefail
cd "${0:a:h}"
[[ "$PWD" == /Volumes/SkyArcStorage/Diagnostics/DuoGPU/231/Arc07/jobs/A1 ]]
[[ -d "/Volumes/VOL 2026/External Cached/SkyArc" && -d "/Volumes/SkyArcStorage/Workspace/SkyArcEngine" ]]
mkdir -p tmp
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1 VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
MODEL=/Volumes/SkyArcStorage/Workspace/SkyArcEngine/.local/py128/bin/python3
function a1_run_py() { nice -n 12 /usr/bin/python3 -B -u "$@"; }
shasum -a 256 -c prereg.sha256
if [[ "${1:-}" == --rebuild ]]; then
    zsh replay.sh 1 7 6 2 3 4 5
    nice -n 12 "$MODEL" -B -u trace08.py
    a1_run_py packets.py --material-only
    a1_run_py packets.py
    nice -n 12 "$MODEL" -B -u apertures.py
    a1_run_py ticks231.py
fi
a1_run_py routes.py
a1_run_py owners.py
a1_run_py p1.py
a1_run_py n01.py
a1_run_py fountain.py
a1_run_py low.py
a1_run_py controls.py
a1_run_py scope.py
a1_run_py package231.py
a1_run_py verify231.py --self-test --include-excluded ../../runs/01-f ../../runs/02-f
a1_run_py flight_compare.py
a1_run_py verify231.py --predict ../../runs/02-f/data/nora.csv > expected-02-f.csv
a1_run_py finalcheck.py
