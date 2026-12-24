#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
python3 -Bu tools/slot.py abcontrols bash tools/native2base.sh
python3 -Bu tools/slot.py e2controls bash jobs/E2/r2/main.sh >logs/e2self.log 2>&1 || { tail -16 logs/e2self.log; exit 1; }
tail -3 logs/e2self.log
