#!/bin/bash
set -euo pipefail
cd /Volumes/SkyArcStorage/Diagnostics/MacShader/Arc07-Q2
export TMPDIR=$PWD/tmp
export PYTHONDONTWRITEBYTECODE=1
for group in C D;do
 manifest=SHA256SUMS
 if [ "$group" = C ]; then manifest=handoff.sha256;fi
 (cd jobs/$group/r2 && shasum -a 256 -c "$manifest") >logs/$group-r2-endseal.txt
done
python3 -B jobs/E1/r2/lineage.py --out archive/lineageCD.tsv jobs/C/r2 jobs/D/r2
MAC_LINEAGE="$PWD/archive/lineageCD.tsv" archive/native03 mac_lineage_files --ignored --nocapture
