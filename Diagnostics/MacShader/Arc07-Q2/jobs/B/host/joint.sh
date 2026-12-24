#!/bin/bash
# Same-binary comparison on native04. GPU: main thread only, no other compile.
# run3.py takes the GPU lock itself, so do NOT wrap this in slot.py.
#   bash jobs/B/host/joint.sh [0 daylight | 1 clear dusk]
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
cd "$M"; export TMPDIR="$M/tmp" PYTHONDONTWRITEBYTECODE=1
p=${1:-0}; case $p in 0) s=;; 1) s=d;; *) exit 2;; esac
go() { python3 -Bu tools/run3.py "$@" --binary native04 --period "$p"; }
python3 -B jobs/B/host/costs.py --table jobs/B/host/selector.csv --need-mixed
go "q4w$s" F F W0 W1 Wcn Wc F --read
python3 -Bu tools/audit.py "q4w$s"
python3 -Bu tools/inspect3.py "q4w$s"
go "t4wa$s" F F W0 W1 Wcn Wc F
go "t4wb$s" F Wc Wcn W1 W0 F F
python3 -Bu tools/stats.py "r4w$s" "t4wa$s" "t4wb$s"
python3 -Bu tools/inspect3.py "t4wa$s" "t4wb$s"
python3 -B jobs/B/host/costs.py "t4wa$s" "t4wb$s"
