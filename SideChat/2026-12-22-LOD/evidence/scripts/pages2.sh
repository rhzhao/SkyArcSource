#!/bin/bash
# LOD-02 builder: all pages in one process. usage: LOD_HOME=.. pages2.sh [page ids]
set -euo pipefail
. "$(dirname "$0")/env.sh"
"$L/target/lab/release/lodlab" build "$L/data/pages" "$L/data/lod" "$@" > "$L/tmp/build.csv"
[[ $# -gt 0 ]] || cp "$L/tmp/build.csv" "$L/data/build.csv"
