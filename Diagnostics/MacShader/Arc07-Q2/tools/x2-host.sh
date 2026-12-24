#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
(cd jobs/X/r2;shasum -a 256 -c handoff.sha256)>logs/X2-in.log
bash jobs/X/r2/main.sh x2 x02 >logs/X2-compile.log 2>&1 || { tail -14 logs/X2-compile.log;exit 1; }
tail -1 logs/X2-compile.log
bash jobs/E1/x2/replay.sh >logs/X2-seq.log 2>&1 || { tail -14 logs/X2-seq.log;exit 1; }
tail -1 logs/X2-seq.log
(cd jobs/X/r2;shasum -a 256 -c handoff.sha256)>logs/X2-out.log
