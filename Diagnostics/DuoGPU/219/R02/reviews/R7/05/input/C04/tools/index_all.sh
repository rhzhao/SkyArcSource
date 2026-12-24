#!/bin/bash
# Dump every compact page (district, page) and run the locality replay. Read only.
set -euo pipefail
cd "$(dirname "$0")/.."
export TMPDIR="$PWD/tmp" PYTHONDONTWRITEBYTECODE=1
S=/Volumes/SkyArcStorage/Diagnostics/DuoGPU/219/R02/packages/dev221c/proof/src
for spec in 01:0 02:0 02:1 03:0 04:0 04:1 04:2 04:3 04:4 04:5 05:0 06:0 06:1 06:2 06:3 06:4 06:5 06:6 07:0 07:1 07:2 08:0; do
  d=${spec%%:*}; p=${spec##*:}; f=tmp/page-$d-$p.bin
  [ -f "$f" ] || python3 -B tools/dump_page.py "$S" "$d" "$p" "$f" > /dev/null
  tmp/index_stats "$f"
  rm -f "$f"
done
