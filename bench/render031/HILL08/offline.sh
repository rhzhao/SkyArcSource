#!/bin/bash
# HILL08 offline CPU report (main thread only; needs a test binary built from
# D/jobs/HILL08/root, e.g. `bash build.sh hill08 jobs/HILL08/root`).
# No Metal device is used. Writes summary.csv, worst.csv, levels.pgm,
# reasons.pgm and fine.pgm into a new directory and fails on any crack.
#   bash HILL08/offline.sh <exe name in D/bin> <new tag> [HILL08_* overrides]
set -euo pipefail
V=/Volumes/SkyArcStorage
D=$V/Diagnostics/Metal217
exe="$D/bin/${1:?exe}"
out="$D/jobs/HILL08/offline/${2:?tag}"
[[ $2 =~ ^[a-zA-Z0-9_]+$ && -x $exe && ! -e $out ]]
mkdir -p "$D/jobs/HILL08/offline" "$D/jobs/HILL08/tmp"
env -i PATH="$PATH" HOME="$HOME" TMPDIR="$D/jobs/HILL08/tmp" SKYARC_HILL08_OUT="$out" \
  ${HILL08_TOL:+SKYARC_HILL08_TOL=$HILL08_TOL} ${HILL08_BLOCK:+SKYARC_HILL08_BLOCK=$HILL08_BLOCK} \
  ${HILL08_SLOPE:+SKYARC_HILL08_SLOPE=$HILL08_SLOPE} ${HILL08_CREST:+SKYARC_HILL08_CREST=$HILL08_CREST} \
  ${HILL08_SHORE:+SKYARC_HILL08_SHORE=$HILL08_SHORE} \
  "$exe" apple::trace::hill08_offline --ignored --exact --nocapture --test-threads=1
cat "$out/summary.csv"
