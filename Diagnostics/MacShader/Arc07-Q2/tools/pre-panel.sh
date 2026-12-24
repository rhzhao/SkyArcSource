#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
bash tools/comparisons.sh t2xi{0,1} t2x{0,1}
bash tools/early-recheck.sh
python3 -Bu tools/slot.py reAudit bash tools/counterfix.sh
python3 -Bu tools/slot.py verifyABC3 bash tools/ready-slot-review.sh
python3 -Bu tools/slot.py verifyC3 zsh jobs/C/r3/run.sh
bash tools/late-tests.sh motion solo qe tc
