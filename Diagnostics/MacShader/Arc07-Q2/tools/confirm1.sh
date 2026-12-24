#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
python3 -Bu tools/run3.py confirm1 F F A1 F B1 F A0 F B0 F B0 F A0 F B1 F A1 F F --binary native03
python3 -Bu tools/stats.py confirm1 confirm1
python3 -Bu tools/inspect3.py confirm1
