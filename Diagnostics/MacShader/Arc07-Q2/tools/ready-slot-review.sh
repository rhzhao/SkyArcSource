#!/bin/bash
set -eu -o pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD/tmp
python3 -B tools/recheck-slots.py q2a{0,1} t2a{0,1}{up,down}
python3 -B tools/share.py t2a{0,1}{up,down}
bash tools/review-bind.sh
