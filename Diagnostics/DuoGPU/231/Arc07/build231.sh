#!/bin/bash
set -euo pipefail
export H="$(cd "$(dirname "$0")" && pwd -P)" S=/Volumes/SkyArcStorage/Workspace/SkyArcEngine
export TMPDIR="$H/tmp" PYTHONPATH="$S/bench/render032" PYTHONDONTWRITEBYTECODE=1 CARGO_NET_OFFLINE=true SKYARC_EXPERIMENT219=on
export W="$H/work/f${3:-231}"
bash "$S/bench/render033/build.sh" "$1" "$2" lab218::tests::
