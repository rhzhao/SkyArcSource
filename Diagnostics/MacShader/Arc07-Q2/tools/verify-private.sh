#!/bin/bash
set -euo pipefail
M=/Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
cd "$M/work/host3"
. ./tools/rust-env.sh
cd "$M"
export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD/tmp
if [[ "$#" -eq 1 ]];then export MODE=fixed MAC_PERIOD=$M/work/host5/graphics/src/apple/mac_period.rs;fi
zsh jobs/A/r3/run.sh
