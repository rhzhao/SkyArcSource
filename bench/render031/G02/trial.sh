#!/bin/bash
set -euo pipefail
cd "$K"
case "$1" in
  hybrid*|check*) if [[ -e "$D/NO_HYBRID" ]];then echo "N02 veto — no skip in any helper pass on this revision";exit 31;fi;;
esac
export EXE="${EXE:-glass2}" G02_SRC="${G02_SRC:-$D/kernels/v1/bench.metal}" G02_MODE="$1"
args="${3:-1:1:time}"
python3 -B serial.py python3 -B nora.py "${CAPTURE:-Capture02}:$args:$2"
