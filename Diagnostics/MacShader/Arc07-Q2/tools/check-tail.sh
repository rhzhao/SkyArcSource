#!/bin/bash
set -eu -o pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp PYTHONDONTWRITEBYTECODE=1
seq=(seqx{0,1} seqxi{0,1} seqa{0,1} seqb{0,1} seqc{0,1} seqd{0,1} seqwide{0,1} seqhelp{0,1} repa{0,1} repx{0,1})
python3 -Bu tools/byphase.py "${seq[@]}"
python3 -Bu tools/cross_forward.py t2 seq
