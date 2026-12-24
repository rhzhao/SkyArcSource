#!/bin/bash
set -eu -o pipefail
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD/tmp
python3 -Bu tools/check-route.py
python3 -Bu tools/fixed_recap.py r1 r1x confirm1 t2a{0,1} t2b{0,1} t2x{0,1} t2xi{0,1} t2solo{0,1}
bash tools/comparisons.sh r1x confirm1 t2a{0,1} t2b{0,1} t2x{0,1} t2xi{0,1} t2solo{0,1} t2e0
