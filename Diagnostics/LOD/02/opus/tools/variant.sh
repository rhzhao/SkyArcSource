#!/bin/bash
# Build some pages with given options into tmp/v_<name>. variant.sh name opts pages...
set -euo pipefail
export LOD_HOME=/Volumes/SkyArcStorage/Diagnostics/LOD/02/opus; . $LOD_HOME/../env.sh
n=$1; o=$2; shift 2; mkdir -p $L/tmp/v_$n
LOD_OPT=$o $L/target/dbg/release/lodlab build $L/data/pages $L/tmp/v_$n "$@" > $L/tmp/v_$n.csv
