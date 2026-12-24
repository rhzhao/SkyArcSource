#!/bin/bash
# 02/M3 R4msl: regenerate outputs and run the static checker on every library/mode.
set -euo pipefail
cd "$(dirname "$0")"
. /Volumes/SkyArcStorage/Workspace/SkyArcEngine/bench/render032/env.sh
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
A="$D/baseline/A1"
python3 -B -c "
import sys; sys.dont_write_bytecode=True; sys.path.insert(0,'.')
import patch as P, os
from pathlib import Path
A=Path(os.environ['D'])/'baseline/A1'
for mode in ('split','on','sea'):
    (Path('out')/mode).mkdir(parents=True, exist_ok=True)
    for n in P.NAMES:
        (Path('out')/mode/n).write_text(P.transform((A/n).read_text(),mode))
"
fail=0
for mode in split on sea; do
  case $mode in split) al=();; on) al=(--allow water_radiance);; sea) al=(--allow water_radiance,sea_fs);; esac
  for n in hardware daylight clear_dusk nocturnal night; do
    if out=$(python3 -B check_msl.py "$A/$n.metal" "out/$mode/$n.metal" ${al[@]+"${al[@]}"} --m3); then :; else fail=1; fi
    echo "$mode $n: $(echo "$out" | tr '\n' ' ')"
  done
done
exit $fail
